"""GitDiffParser — extracts diff and metadata from a Git repository."""
from __future__ import annotations
import re
import subprocess
from pathlib import Path
from typing import List, Optional
from .schemas import DiffContext


# ── DiffCleaner ───────────────────────────────────────────────────────────────

class DiffCleaner:
    """Clean raw git diff output to reduce token usage and noise.

    Removes or compresses:
    - index/mode lines  (e.g. "index 3f2a1b4..8c9d2e1 100644")
    - binary file notices
    - blank-only changed lines  ("- " / "+  ")
    - excess context lines (keeps at most `context_lines` unchanged lines
      per hunk, instead of git's default 3)

    The cleaned diff is stored in DiffContext.clean_diff; raw_diff is kept
    intact for any caller that needs the original.
    """

    # Lines that are pure metadata and carry no semantic value for the LLM
    _NOISE_PATTERNS = re.compile(
        r"^("
        r"index [0-9a-f]+\.\.[0-9a-f]+.*"   # index line
        r"|old mode \d+"                      # file mode change
        r"|new mode \d+"
        r"|deleted file mode \d+"
        r"|new file mode \d+"
        r"|similarity index \d+%"
        r"|rename from .*"
        r"|rename to .*"
        r")$"
    )

    def __init__(self, context_lines: int = 2):
        """
        Args:
            context_lines: How many unchanged context lines to keep around
                           each changed hunk. Default 2 (git uses 3).
                           Set to 0 to keep only changed lines.
        """
        self.context_lines = context_lines

    def clean(self, raw_diff: str) -> str:
        """Return a cleaned, token-efficient version of the diff."""
        if not raw_diff.strip():
            return raw_diff

        file_blocks = self._split_into_file_blocks(raw_diff)
        cleaned_blocks = [self._clean_file_block(b) for b in file_blocks]
        return "\n".join(b for b in cleaned_blocks if b.strip())

    # ── file block splitting ──────────────────────────────────────────────────

    @staticmethod
    def _split_into_file_blocks(diff: str) -> List[str]:
        """Split a multi-file diff into per-file blocks."""
        blocks: List[str] = []
        current: List[str] = []
        for line in diff.splitlines():
            if line.startswith("diff --git") and current:
                blocks.append("\n".join(current))
                current = []
            current.append(line)
        if current:
            blocks.append("\n".join(current))
        return blocks

    # ── per-file cleaning ─────────────────────────────────────────────────────

    def _clean_file_block(self, block: str) -> str:
        lines = block.splitlines()
        out: List[str] = []

        for line in lines:
            # Always keep file header lines (diff --git, ---, +++)
            if (line.startswith("diff --git")
                    or line.startswith("--- ")
                    or line.startswith("+++ ")):
                out.append(line)
                continue

            # Binary file notice — replace with compact marker
            if "Binary files" in line and "differ" in line:
                out.append("[binary file changed]")
                continue

            # Drop pure metadata noise
            if self._NOISE_PATTERNS.match(line):
                continue

            # Drop blank-only change lines ("- " or "+   " with nothing else)
            if len(line) >= 1 and line[0] in ("+", "-"):
                content = line[1:]
                if content.strip() == "":
                    continue

            out.append(line)

        # Compress context lines inside each hunk
        return self._compress_context("\n".join(out))

    # Context lines that are structurally meaningful even when unchanged.
    # These help the LLM understand *where* in the code a change occurs.
    _SEMANTIC_ANCHOR_RE = re.compile(
        r"^\s*("
        # Python
        r"def |class |async def |lambda "
        r"|@\w+"                               # decorators
        # JS / TS
        r"|function |const |let |var |=>"
        r"|class |interface |type |enum "
        r"|export |import "
        # Java / C# / C++ / Go
        r"|public |private |protected |static |override "
        r"|void |int |bool |string |float |double "
        r"|struct |impl |fn |func "
        # General structural
        r"|if |else|elif |for |while |switch |case |try |catch |finally "
        r"|return |raise |throw |yield "
        r"|#\s*(region|pragma|include|define)"
        r")"
    )

    def _compress_context(self, block: str) -> str:
        """Semantic-aware context compression.

        Unchanged context lines are kept when they:
          1. Fall within the first ``context_lines`` physical lines after a
             hunk header or changed line  (original behaviour), OR
          2. Match ``_SEMANTIC_ANCHOR_RE`` — function/class signatures,
             control-flow keywords, decorators, etc. — regardless of their
             physical position, because they anchor the LLM's understanding
             of where in the code the change occurs.

        Lines that are neither changed nor semantically anchored AND exceed
        the physical budget are replaced with a single ``[... N lines ...]``
        placeholder so the reader still knows content was omitted.
        """
        if self.context_lines < 0:
            return block  # compression disabled

        lines = block.splitlines()
        result: List[str] = []
        consecutive_context = 0   # physical unchanged-line counter
        skipped = 0               # lines dropped since last non-skipped line

        def _flush_skipped() -> None:
            nonlocal skipped
            if skipped > 0:
                result.append(f" [... {skipped} unchanged lines ...]")
                skipped = 0

        for line in lines:
            # ── structural headers always pass through ────────────────────
            if (line.startswith("@@")
                    or line.startswith("diff ")
                    or line.startswith("--- ")
                    or line.startswith("+++ ")):
                _flush_skipped()
                consecutive_context = 0
                result.append(line)
                continue

            is_context = line.startswith(" ") or line == ""

            if not is_context:
                # Changed line (+/-): always keep, reset counter
                _flush_skipped()
                consecutive_context = 0
                result.append(line)
                continue

            # ── unchanged context line ────────────────────────────────────
            content = line[1:] if line.startswith(" ") else line

            # Semantic anchor: keep unconditionally regardless of position
            if self._SEMANTIC_ANCHOR_RE.match(content):
                _flush_skipped()
                consecutive_context = 0   # reset physical budget after anchor
                result.append(line)
                continue

            # Within physical budget: keep
            consecutive_context += 1
            if consecutive_context <= self.context_lines:
                _flush_skipped()
                result.append(line)
            else:
                # Over budget and not a semantic anchor: drop & track
                skipped += 1

        _flush_skipped()
        return "\n".join(result)

    # ── token estimator (rough) ───────────────────────────────────────────────

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """Rough token estimate: ~4 chars per token for code."""
        return len(text) // 4


# ── GitDiffParser ─────────────────────────────────────────────────────────────

class GitDiffParser:
    """Parse staged diff (or last commit diff) from a git repository."""

    def __init__(self, repo_path: str = ".", clean_diff: bool = True,
                 context_lines: int = 2):
        """
        Args:
            repo_path:     Path to the git repository.
            clean_diff:    Whether to clean the diff before storing.
                           Raw diff is always available as DiffContext.raw_diff.
            context_lines: Context lines to keep per hunk when cleaning.
        """
        self.repo_path = Path(repo_path).resolve()
        self.clean_diff = clean_diff
        self._cleaner = DiffCleaner(context_lines=context_lines)

    def parse(self, staged_only: bool = True) -> DiffContext:
        diff = self._get_diff(staged=staged_only)
        if not diff.strip() and staged_only:
            diff = self._get_diff(staged=False)
        files  = self._changed_files()
        branch = self._current_branch()
        stats  = self._diff_stats()
        return self._make_context(diff, files, branch, stats)

    def parse_from_string(self, diff_str: str) -> DiffContext:
        files = self._extract_files_from_diff(diff_str)
        return self._make_context(diff_str, files)

    # ── internal helpers ──────────────────────────────────────────────────────

    def _make_context(self, raw: str, files: List[str],
                      branch: str = "unknown", stats: str = "") -> DiffContext:
        cleaned = self._cleaner.clean(raw) if self.clean_diff else raw
        return DiffContext(
            raw_diff=cleaned,       # modules downstream use raw_diff
            files_changed=files,
            branch=branch,
            stats=stats,
            original_diff=raw,      # full original kept for reference
        )

    def _run(self, *args: str) -> str:
        result = subprocess.run(
            ["git", *args],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return (result.stdout or "").strip()

    def _get_diff(self, staged: bool) -> str:
        if staged:
            return self._run("diff", "--cached")
        return self._run("diff", "HEAD")

    def _changed_files(self) -> List[str]:
        out = self._run("diff", "--cached", "--name-only")
        if not out:
            out = self._run("diff", "--name-only", "HEAD")
        return [f for f in out.splitlines() if f]

    def _current_branch(self) -> str:
        return self._run("rev-parse", "--abbrev-ref", "HEAD") or "unknown"

    def _diff_stats(self) -> str:
        out = self._run("diff", "--cached", "--stat")
        if not out:
            out = self._run("diff", "--stat", "HEAD")
        lines = out.splitlines()
        return lines[-1] if lines else ""

    @staticmethod
    def _extract_files_from_diff(diff_str: str) -> List[str]:
        files = []
        for line in diff_str.splitlines():
            if line.startswith("diff --git"):
                parts = line.split(" ")
                if len(parts) >= 4:
                    files.append(parts[3][2:])
        return files
