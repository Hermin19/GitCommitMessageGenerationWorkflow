"""CommitTemplateManager — per-repo commit message template configuration."""
from __future__ import annotations
import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import List

DEFAULT_TYPES = [
    "feat", "fix", "docs", "style", "refactor",
    "perf", "test", "chore", "ci", "build", "revert",
]


@dataclass
class CommitTemplate:
    """Project-level commit message configuration."""
    # Core
    allowed_types: List[str] = field(default_factory=lambda: list(DEFAULT_TYPES))
    suggested_scopes: List[str] = field(default_factory=list)

    # Length constraints (both aliases accepted)
    max_subject_len: int = 50
    max_subject_length: int = 50
    max_total_len: int = 72

    # Language (both aliases accepted)
    language: str = "en"
    preferred_language: str = "en"

    # Style
    custom_examples: List[str] = field(default_factory=list)
    project_name: str = ""
    convention_notes: str = ""

    # Extended fields used by WebUI
    require_scope: bool = False
    extra_instruction: str = ""
    footer_template: str = ""

    # ── helpers ───────────────────────────────────────────────────────────────
    def effective_language(self) -> str:
        return self.preferred_language or self.language or "en"

    def effective_max_subject(self) -> int:
        return self.max_subject_length or self.max_subject_len or 50

    def to_prompt_rules(self) -> str:
        lines = [
            f"- Allowed types: {', '.join(self.allowed_types)}",
            f"- Subject max length: {self.effective_max_subject()} characters",
            f"- Total message max length: {self.max_total_len} characters",
        ]
        if self.require_scope:
            lines.append("- Scope is REQUIRED on every commit")
        if self.suggested_scopes:
            lines.append(f"- Suggested scopes: {', '.join(self.suggested_scopes)}")
        if self.convention_notes:
            lines.append(f"- Team convention: {self.convention_notes}")
        if self.extra_instruction:
            lines.append(f"- Additional rule: {self.extra_instruction}")
        if self.effective_language() == "zh":
            lines.append("- Write the subject in Chinese (no more than 20 Chinese characters)")
        return "\n".join(lines)

    def to_prompt_hint(self) -> str:
        """Alias for backward compatibility."""
        return self.to_prompt_rules()

    def to_validator_rules(self) -> dict:
        return {
            "allowed_types": self.allowed_types,
            "max_subject_len": self.effective_max_subject(),
            "max_total_len": self.max_total_len,
            "require_scope": self.require_scope,
            "language": self.effective_language(),
        }

    def validate_type(self, commit_type: str) -> bool:
        return commit_type.lower() in [t.lower() for t in self.allowed_types]


class CommitTemplateManager:
    CONFIG_FILENAME = ".gcmg_config.json"

    def __init__(self, repo_path: str = "."):
        self.repo_path = Path(repo_path).resolve()
        self._config_path = self.repo_path / self.CONFIG_FILENAME

    @property
    def config_path(self) -> Path:
        return self._config_path

    def load(self) -> CommitTemplate:
        try:
            if self._config_path.exists():
                data = json.loads(self._config_path.read_text(encoding="utf-8"))
                valid = CommitTemplate.__dataclass_fields__
                return CommitTemplate(**{k: v for k, v in data.items() if k in valid})
        except Exception:
            pass
        return CommitTemplate()

    def save(self, template: CommitTemplate) -> Path:
        # Keep alias pairs in sync
        template.max_subject_length = template.effective_max_subject()
        template.max_subject_len    = template.max_subject_length
        template.preferred_language = template.effective_language()
        template.language           = template.preferred_language
        self._config_path.write_text(
            json.dumps(asdict(template), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return self._config_path

    def exists(self) -> bool:
        return self._config_path.exists()

    def reset(self) -> CommitTemplate:
        if self._config_path.exists():
            self._config_path.unlink()
        return CommitTemplate()
