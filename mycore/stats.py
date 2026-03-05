"""RepoStats — commit type distribution and hot file analysis."""
from __future__ import annotations
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import List, Tuple, Dict, Optional
from dataclasses import dataclass, field

_CC_RE = re.compile(r"^(\w+)[\(:]")


@dataclass
class RepoStatsResult:
    total_commits: int
    type_distribution: Dict[str, int]      # type -> count
    top_files: List[Tuple[str, int]]       # (filepath, change_count)
    date_range: Tuple[str, str]            # (oldest, newest)
    authors: Dict[str, int]                # author -> commit count


class RepoStats:
    """Analyse git history and produce repository statistics."""

    def __init__(self, repo_path: str = "."):
        self.repo_path = Path(repo_path).resolve()

    def analyse(self, max_commits: int = 500) -> RepoStatsResult:
        commits   = self._fetch_commits(max_commits)
        type_dist = self._type_distribution(commits)
        top_files = self._top_files(max_commits)
        dates     = self._date_range(commits)
        authors   = self._author_counts(commits)
        return RepoStatsResult(
            total_commits=len(commits),
            type_distribution=type_dist,
            top_files=top_files,
            date_range=dates,
            authors=authors,
        )

    # ── git helpers ───────────────────────────────────────────────────────────

    def _run(self, *args: str) -> str:
        r = subprocess.run(
            ["git", *args], cwd=self.repo_path,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        return (r.stdout or "").strip()

    def _fetch_commits(self, max_count: int) -> List[Dict]:
        out = self._run("log", f"--max-count={max_count}",
                        "--pretty=format:%h|||%s|||%an|||%ad", "--date=short")
        rows = []
        for line in out.splitlines():
            parts = line.split("|||")
            if len(parts) == 4:
                rows.append({"hash": parts[0], "subject": parts[1],
                             "author": parts[2], "date": parts[3]})
        return rows

    def _type_distribution(self, commits: List[Dict]) -> Dict[str, int]:
        counter: Counter = Counter()
        for c in commits:
            m = _CC_RE.match(c["subject"].strip())
            counter[m.group(1).lower() if m else "other"] += 1
        return dict(counter.most_common())

    def _top_files(self, max_commits: int, top_n: int = 10) -> List[Tuple[str, int]]:
        out = self._run("log", f"--max-count={max_commits}",
                        "--pretty=format:", "--name-only")
        counter: Counter = Counter()
        for line in out.splitlines():
            line = line.strip()
            if line:
                counter[line] += 1
        return counter.most_common(top_n)

    def _date_range(self, commits: List[Dict]) -> Tuple[str, str]:
        dates = [c["date"] for c in commits if c["date"]]
        if not dates:
            return ("unknown", "unknown")
        return (dates[-1], dates[0])

    def _author_counts(self, commits: List[Dict]) -> Dict[str, int]:
        counter: Counter = Counter(c["author"] for c in commits)
        return dict(counter.most_common())
