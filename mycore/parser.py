"""GitDiffParser — extracts diff and metadata from a Git repository."""
import subprocess
from pathlib import Path
from models.schemas import DiffContext


class GitDiffParser:
    """Parse staged diff (or last commit diff) from a git repository."""
    """This class provides methods to extract the current diff, list of changed files, current branch, and diff stats from a Git repository. """
    """It can also build a DiffContext directly from a raw diff string, which is useful for testing or WebUI inputs."""

    def __init__(self, repo_path: str = "."):
        self.repo_path = Path(repo_path).resolve()

    # ── public API ──────────────────────────────────────────────────────────

    def parse(self, staged_only: bool = True) -> DiffContext:
        """Return a DiffContext for the current repo state.

        Args:
            staged_only: If True, use `git diff --cached` (staged changes).
                         If False, fall back to `git diff HEAD` (all changes).
        """
        diff = self._get_diff(staged=staged_only)

        # If staged diff is empty, try unstaged as fallback
        # This allows the tool to work even if the user forgot to stage their changes, while still preferring staged changes when available.
        if not diff.strip() and staged_only:
            diff = self._get_diff(staged=False)

        files = self._changed_files()
        branch = self._current_branch()
        stats = self._diff_stats()

        return DiffContext(
            raw_diff=diff,
            files_changed=files,
            branch=branch,
            stats=stats,
        )

    def parse_from_string(self, diff_str: str) -> DiffContext:
        """Build a DiffContext directly from a diff string (useful for tests/WebUI)."""
        files = self._extract_files_from_diff(diff_str)
        return DiffContext(raw_diff=diff_str, files_changed=files)

    # ── private helpers ──────────────────────────────────────────────────────

    # def _run(self, *args: str) -> str:
    #     result = subprocess.run(
    #         ["git", *args],
    #         cwd=self.repo_path,
    #         capture_output=True,
    #         text=True,
    #     )
    #     return result.stdout.strip()
    def _run(self, *args: str) -> str:
        result = subprocess.run(
            ["git", *args],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",  # 修复 GBK 问题
            errors="replace",  # 遇到非法字符替换而不是崩溃
        )
        return (result.stdout or "").strip()  # 修复 None 问题

    def _get_diff(self, staged: bool) -> str:
        if staged:
            return self._run("diff", "--cached")
        return self._run("diff", "HEAD")

    def _changed_files(self) -> list[str]:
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
        # Return just the summary line (last line)
        lines = out.splitlines()
        return lines[-1] if lines else ""

    @staticmethod
    def _extract_files_from_diff(diff_str: str) -> list[str]:
        files = []
        for line in diff_str.splitlines():
            if line.startswith("diff --git"):
                # diff --git a/foo.py b/foo.py
                parts = line.split(" ")
                if len(parts) >= 4:
                    files.append(parts[3][2:])  # strip "b/"
        return files
