"""Shared data models for git-commit-gen."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional, Dict


@dataclass
class DiffContext:
    """Parsed output from GitDiffParser."""
    raw_diff: str                                    # cleaned diff (sent to LLM)
    files_changed: List[str] = field(default_factory=list)
    branch: str = "unknown"
    stats: str = ""
    original_diff: str = ""                          # raw unmodified diff

    @property
    def is_empty(self) -> bool:
        return not self.raw_diff.strip()

    @property
    def token_estimate(self) -> int:
        """Rough token count for the cleaned diff (~4 chars/token)."""
        return len(self.raw_diff) // 4

    @property
    def compression_ratio(self) -> float:
        """How much the diff was reduced (0.0 = no original, 1.0 = fully compressed)."""
        if not self.original_diff:
            return 0.0
        return 1.0 - len(self.raw_diff) / max(len(self.original_diff), 1)


@dataclass
class ValidationResult:
    """Output from CommitValidator."""
    valid: bool
    message: str
    errors: List[str] = field(default_factory=list)
    suggested_fix: Optional[str] = None

    def __str__(self) -> str:
        if self.valid:
            return f"Valid: {self.message}"
        return f"Invalid: {', '.join(self.errors)}\n   Fix: {self.suggested_fix or 'n/a'}"


@dataclass
class ClusterResult:
    """Output from CommitCluster."""
    labels: List[int]
    representatives: List[str]
    cluster_names: Dict[int, str]
    n_clusters: int
    style_summary: str


@dataclass
class ReviewIssue:
    """A single issue found during code review."""
    severity: str          # "error" | "warning" | "info"
    category: str          # "bug" | "security" | "style" | "performance" | "todo"
    file: str
    description: str
    suggestion: str = ""


@dataclass
class ReviewResult:
    """Output from CodeReviewer."""
    summary: str
    issues: List[ReviewIssue] = field(default_factory=list)
    score: int = 0         # 0-100 overall quality score
    approved: bool = False

    @property
    def errors(self) -> List[ReviewIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> List[ReviewIssue]:
        return [i for i in self.issues if i.severity == "warning"]


@dataclass
class ChangelogEntry:
    """A single parsed commit entry for changelog."""
    commit_hash: str
    commit_type: str       # feat, fix, docs, etc.
    scope: str
    subject: str
    breaking: bool = False
    raw_message: str = ""


@dataclass
class ChangelogResult:
    """Output from ChangelogGenerator."""
    version: str
    date: str
    sections: Dict[str, List[ChangelogEntry]]   # type -> entries
    markdown: str                                # final rendered markdown
    breaking_changes: List[ChangelogEntry] = field(default_factory=list)


@dataclass
class PRDescription:
    """Output from PRDescriptionGenerator."""
    title: str
    body: str                          # full markdown body
    summary: str                       # one-line summary
    changes: List[str]                 # bullet list of changes
    affected_areas: List[str]          # modules / files affected
    test_suggestions: List[str]        # what to test
    breaking: bool = False
    commit_count: int = 0


@dataclass
class QAMessage:
    """A single turn in the git history Q&A conversation."""
    role: str                          # "user" | "assistant"
    content: str


@dataclass
class QAResult:
    """Output from GitHistoryQA."""
    answer: str
    sources: List[str]                 # relevant commit hashes / messages used
    conversation: List[QAMessage] = field(default_factory=list)
