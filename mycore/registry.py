"""RepoRegistry — persist and manage multiple local git repositories."""
from __future__ import annotations
import json
import subprocess
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import List, Optional

REGISTRY_FILE = Path.home() / ".gcmg_repos.json"


@dataclass
class RepoEntry:
    name: str
    local_path: str
    remote_url: str = ""
    description: str = ""

    def exists(self) -> bool:
        return Path(self.local_path).is_dir()

    def is_git_repo(self) -> bool:
        return (Path(self.local_path) / ".git").is_dir()

    def current_branch(self) -> str:
        try:
            r = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=self.local_path, capture_output=True,
                text=True, encoding="utf-8", errors="replace",
            )
            return r.stdout.strip() or "unknown"
        except Exception:
            return "unknown"

    def last_commit(self) -> str:
        try:
            r = subprocess.run(
                ["git", "log", "-1", "--pretty=format:%s (%ad)", "--date=short"],
                cwd=self.local_path, capture_output=True,
                text=True, encoding="utf-8", errors="replace",
            )
            return r.stdout.strip() or "no commits"
        except Exception:
            return "unknown"

    def commit_count(self) -> int:
        try:
            r = subprocess.run(
                ["git", "rev-list", "--count", "HEAD"],
                cwd=self.local_path, capture_output=True,
                text=True, encoding="utf-8", errors="replace",
            )
            return int(r.stdout.strip())
        except Exception:
            return 0

    def has_staged_changes(self) -> bool:
        try:
            r = subprocess.run(
                ["git", "diff", "--cached", "--quiet"],
                cwd=self.local_path, capture_output=True,
            )
            return r.returncode != 0
        except Exception:
            return False

    def has_unstaged_changes(self) -> bool:
        try:
            r = subprocess.run(
                ["git", "diff", "--quiet"],
                cwd=self.local_path, capture_output=True,
            )
            return r.returncode != 0
        except Exception:
            return False


class RepoRegistry:
    """Load, save, and manage a list of RepoEntry records."""

    def __init__(self, registry_file: Path = REGISTRY_FILE):
        self._file = registry_file
        self._repos: List[RepoEntry] = []
        self.load()

    # ── persistence ───────────────────────────────────────────────────────────

    def load(self) -> None:
        try:
            if self._file.exists():
                data = json.loads(self._file.read_text(encoding="utf-8"))
                self._repos = [RepoEntry(**r) for r in data]
        except Exception:
            self._repos = []

    def save(self) -> None:
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            self._file.write_text(
                json.dumps([asdict(r) for r in self._repos],
                           ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    # ── CRUD ──────────────────────────────────────────────────────────────────

    def add(self, name: str, local_path: str,
            remote_url: str = "", description: str = "") -> RepoEntry:
        # Auto-detect remote if not provided
        if not remote_url:
            remote_url = self._detect_remote(local_path)
        entry = RepoEntry(name=name, local_path=str(Path(local_path).resolve()),
                          remote_url=remote_url, description=description)
        # Replace if same name exists
        self._repos = [r for r in self._repos if r.name != name]
        self._repos.append(entry)
        self.save()
        return entry

    def remove(self, name: str) -> bool:
        before = len(self._repos)
        self._repos = [r for r in self._repos if r.name != name]
        if len(self._repos) < before:
            self.save()
            return True
        return False

    def get(self, name: str) -> Optional[RepoEntry]:
        return next((r for r in self._repos if r.name == name), None)

    def all(self) -> List[RepoEntry]:
        return list(self._repos)

    def names(self) -> List[str]:
        return [r.name for r in self._repos]

    # ── auto-detect ───────────────────────────────────────────────────────────

    @staticmethod
    def _detect_remote(local_path: str) -> str:
        try:
            r = subprocess.run(
                ["git", "remote", "get-url", "origin"],
                cwd=local_path, capture_output=True,
                text=True, encoding="utf-8", errors="replace",
            )
            return r.stdout.strip()
        except Exception:
            return ""

    @staticmethod
    def detect_from_path(local_path: str) -> RepoEntry:
        """Build a RepoEntry by auto-detecting info from a local path."""
        p = Path(local_path).resolve()
        name = p.name
        remote = RepoRegistry._detect_remote(str(p))
        return RepoEntry(name=name, local_path=str(p), remote_url=remote)
