"""CommitValidator — validates commit messages against Conventional Commits spec."""
import re
from typing import Optional
from models.schemas import ValidationResult

# ── Constants ─────────────────────────────────────────────────────────────────

VALID_TYPES = [
    "feat", "fix", "docs", "style", "refactor",
    "perf", "test", "chore", "ci", "build", "revert",
]

# Conventional Commits pattern:
#   type(scope)!: subject
#   type: subject
_PATTERN = re.compile(
    r"^(?P<type>" + "|".join(VALID_TYPES) + r")"
    r"(?:\((?P<scope>[a-z0-9/_-]+)\))?"
    r"(?P<breaking>!)?"
    r": (?P<subject>.+)$",
    re.IGNORECASE,
)

MAX_SUBJECT_LEN = 72


class CommitValidator:
    """Validate a commit message string against Conventional Commits v1.0."""

    def validate(self, message: str) -> ValidationResult:
        message = message.strip()
        errors: list[str] = []

        # Strip multi-line: we validate only the header (first line)
        header = message.splitlines()[0] if message else ""

        match = _PATTERN.match(header)

        if not match:
            errors.append(self._diagnose(header))
            fix = self._suggest_fix(header)
            return ValidationResult(valid=False, message=message, errors=errors, suggested_fix=fix)

        subject = match.group("subject")

        # Subject length
        if len(subject) > MAX_SUBJECT_LEN:
            errors.append(f"Subject too long ({len(subject)} chars, max {MAX_SUBJECT_LEN})")

        # Subject should not end with a period
        if subject.endswith("."):
            errors.append("Subject must not end with a period")

        # Subject should start with lowercase (soft rule)
        if subject and subject[0].isupper():
            errors.append("Subject should start with lowercase (imperative mood)")

        if errors:
            return ValidationResult(
                valid=False,
                message=message,
                errors=errors,
                suggested_fix=self._apply_fixes(match, subject),
            )

        return ValidationResult(valid=True, message=message)

    def is_valid(self, message: str) -> bool:
        return self.validate(message).valid

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _diagnose(header: str) -> str:
        """Return a human-readable error for a completely non-matching header."""
        if not header:
            return "Empty commit message"
        if ": " not in header:
            return f'Missing ": " separator. Expected format: type: subject'
        type_part = header.split(":")[0].rstrip("!")
        scope_match = re.match(r"(\w+)(?:\(.*\))?", type_part)
        if scope_match:
            t = scope_match.group(1).lower()
            if t not in VALID_TYPES:
                return f'Invalid type "{t}". Valid types: {", ".join(VALID_TYPES)}'
        return f'Header does not match Conventional Commits format'

    @staticmethod
    def _suggest_fix(header: str) -> Optional[str]:
        """Best-effort attempt to auto-fix a broken header."""
        if not header:
            return None
        # If there's no type prefix, prepend "chore:"
        if ": " not in header:
            return f"chore: {header.lower().rstrip('.')}"
        parts = header.split(": ", 1)
        raw_type = parts[0].lower().rstrip("!")
        subject = parts[1] if len(parts) > 1 else ""
        # Find closest valid type
        guessed_type = "chore"
        for vt in VALID_TYPES:
            if raw_type.startswith(vt) or vt.startswith(raw_type):
                guessed_type = vt
                break
        return f"{guessed_type}: {subject.lower().rstrip('.')}"

    @staticmethod
    def _apply_fixes(match: re.Match, subject: str) -> str:
        """Fix minor issues in an otherwise valid match."""
        t = match.group("type").lower()
        scope = match.group("scope")
        scope_str = f"({scope})" if scope else ""
        breaking = match.group("breaking") or ""
        fixed_subject = subject.rstrip(".")[0].lower() + subject.rstrip(".")[1:]
        if len(fixed_subject) > MAX_SUBJECT_LEN:
            fixed_subject = fixed_subject[:MAX_SUBJECT_LEN - 3] + "..."
        return f"{t}{scope_str}{breaking}: {fixed_subject}"
