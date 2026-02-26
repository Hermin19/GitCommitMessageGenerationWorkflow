"""Shared data models for git-commit-gen MVP."""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class DiffContext:
    """Parsed output from GitDiffParser."""
    raw_diff: str
    files_changed: list[str] = field(default_factory=list)
    branch: str = "unknown"
    stats: str = ""          # e.g. "3 files changed, 42 insertions"

    @property
    def is_empty(self) -> bool:
        return not self.raw_diff.strip()


@dataclass
class ValidationResult:
    """Output from CommitValidator."""
    valid: bool
    message: str            # the commit message that was validated
    errors: list[str] = field(default_factory=list)
    suggested_fix: Optional[str] = None

    def __str__(self) -> str:
        if self.valid:
            return f"✅ Valid: {self.message}"
        return f"❌ Invalid: {', '.join(self.errors)}\n   Fix: {self.suggested_fix or 'n/a'}"
