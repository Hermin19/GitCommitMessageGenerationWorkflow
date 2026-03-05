"""ChangelogGenerator — generate CHANGELOG.md from git commit history."""
from __future__ import annotations
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict
from .schemas import ChangelogEntry, ChangelogResult

# ── Conventional Commits parser ───────────────────────────────────────────────

_CC_RE = re.compile(
    r"^(?P<type>\w+)(?:\((?P<scope>[^)]+)\))?(?P<breaking>!)?: (?P<subject>.+)$"
)

# Section display order and labels
SECTION_ORDER = [
    ("feat",     "Features"),
    ("fix",      "Bug Fixes"),
    ("perf",     "Performance Improvements"),
    ("refactor", "Code Refactoring"),
    ("docs",     "Documentation"),
    ("test",     "Tests"),
    ("build",    "Build System"),
    ("ci",       "CI/CD"),
    ("chore",    "Chores"),
    ("style",    "Code Style"),
    ("revert",   "Reverts"),
    ("other",    "Other Changes"),
]

SECTION_LABELS = dict(SECTION_ORDER)


class ChangelogGenerator:
    """Generate a structured CHANGELOG.md from git history."""

    def __init__(self, repo_path: str = "."):
        self.repo_path = Path(repo_path).resolve()

    # ── public API ────────────────────────────────────────────────────────────

    def generate(
        self,
        version: str = "Unreleased",
        since: Optional[str] = None,
        until: Optional[str] = None,
        max_commits: int = 200,
    ) -> ChangelogResult:
        """Generate a changelog for the given version/range.

        Args:
            version:     Version tag (e.g. "v1.2.0" or "Unreleased")
            since:       Start ref/tag (e.g. "v1.1.0"). None = from beginning
            until:       End ref/tag (e.g. "HEAD"). None = HEAD
            max_commits: Maximum commits to include
        """
        raw_commits = self._fetch_commits(since, until, max_commits)
        entries = [self._parse_commit(h, m) for h, m in raw_commits]
        entries = [e for e in entries if e is not None]

        sections: Dict[str, List[ChangelogEntry]] = {}
        breaking: List[ChangelogEntry] = []

        for entry in entries:
            t = entry.commit_type if entry.commit_type in SECTION_LABELS else "other"
            sections.setdefault(t, []).append(entry)
            if entry.breaking:
                breaking.append(entry)

        date = datetime.now().strftime("%Y-%m-%d")
        markdown = self._render_markdown(version, date, sections, breaking)

        return ChangelogResult(
            version=version,
            date=date,
            sections=sections,
            markdown=markdown,
            breaking_changes=breaking,
        )

    def save(self, result: ChangelogResult, output_path: Optional[str] = None) -> Path:
        """Write the changelog markdown to a file."""
        path = Path(output_path) if output_path else self.repo_path / "CHANGELOG.md"

        # Prepend to existing file if it exists
        existing = ""
        if path.exists():
            existing = path.read_text(encoding="utf-8")
            # Remove old entry for same version if re-generating
            existing = re.sub(
                rf"## \[{re.escape(result.version)}\].*?(?=## \[|\Z)",
                "",
                existing,
                flags=re.DOTALL,
            ).strip()

        header = "# Changelog\n\nAll notable changes are documented here.\n\n"
        if existing.startswith("# Changelog"):
            content = existing.replace(
                "# Changelog\n\nAll notable changes are documented here.\n\n",
                header + result.markdown + "\n\n",
                1,
            )
        else:
            content = header + result.markdown + ("\n\n" + existing if existing else "")

        path.write_text(content, encoding="utf-8")
        return path

    # ── git helpers ───────────────────────────────────────────────────────────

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

    def _fetch_commits(
        self,
        since: Optional[str],
        until: Optional[str],
        max_count: int,
    ) -> List[tuple]:
        """Return list of (short_hash, subject) tuples."""
        rev_range = ""
        if since and until:
            rev_range = f"{since}..{until}"
        elif since:
            rev_range = f"{since}..HEAD"
        elif until:
            rev_range = until

        cmd = ["log", f"--max-count={max_count}", "--pretty=format:%h|||%s"]
        if rev_range:
            cmd.append(rev_range)

        out = self._run(*cmd)
        if not out:
            return []

        pairs = []
        for line in out.splitlines():
            if "|||" in line:
                h, m = line.split("|||", 1)
                pairs.append((h.strip(), m.strip()))
        return pairs

    # ── commit parser ─────────────────────────────────────────────────────────

    @staticmethod
    def _parse_commit(commit_hash: str, message: str) -> Optional[ChangelogEntry]:
        """Parse a commit message into a ChangelogEntry."""
        m = _CC_RE.match(message.strip())
        if not m:
            # Non-conventional commit: put in "other"
            return ChangelogEntry(
                commit_hash=commit_hash,
                commit_type="other",
                scope="",
                subject=message.strip(),
                breaking=False,
                raw_message=message,
            )
        return ChangelogEntry(
            commit_hash=commit_hash,
            commit_type=m.group("type").lower(),
            scope=m.group("scope") or "",
            subject=m.group("subject"),
            breaking=bool(m.group("breaking")),
            raw_message=message,
        )

    # ── markdown renderer ─────────────────────────────────────────────────────

    @staticmethod
    def _render_markdown(
        version: str,
        date: str,
        sections: Dict[str, List[ChangelogEntry]],
        breaking: List[ChangelogEntry],
    ) -> str:
        lines = [f"## [{version}] — {date}", ""]

        # Breaking changes first
        if breaking:
            lines.append("### Breaking Changes")
            lines.append("")
            for e in breaking:
                scope_str = f"**{e.scope}**: " if e.scope else ""
                lines.append(f"- {scope_str}{e.subject} ([{e.commit_hash}])")
            lines.append("")

        # Sections in defined order
        for type_key, label in SECTION_ORDER:
            entries = sections.get(type_key, [])
            if not entries:
                continue
            lines.append(f"### {label}")
            lines.append("")
            for e in entries:
                scope_str = f"**{e.scope}**: " if e.scope else ""
                breaking_str = " (**BREAKING**)" if e.breaking else ""
                lines.append(f"- {scope_str}{e.subject}{breaking_str} ([{e.commit_hash}])")
            lines.append("")

        return "\n".join(lines).rstrip()
