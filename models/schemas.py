"""Shared data models for git-commit-gen."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional, Dict


@dataclass
class DiffContext:
    """Parsed output from GitDiffParser."""
    raw_diff: str
    files_changed: List[str] = field(default_factory=list)
    branch: str = "unknown"
    stats: str = ""

    @property
    def is_empty(self) -> bool:
        return not self.raw_diff.strip()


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
    labels: List[int]                        # cluster label per commit
    representatives: List[str]              # one representative per cluster
    cluster_names: Dict[int, str]           # cluster_id -> inferred label
    n_clusters: int
    style_summary: str                      # human-readable style description
