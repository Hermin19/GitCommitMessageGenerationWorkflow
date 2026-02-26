"""MVP tests — no LLM calls required (validator + parser logic only)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from mycore.validator import CommitValidator
from mycore.parser import GitDiffParser
from mycore.schemas import DiffContext

validator = CommitValidator()

# ── CommitValidator ───────────────────────────────────────────────────────────

class TestCommitValidator:

    def test_valid_simple(self):
        assert validator.is_valid("feat: add login page")

    def test_valid_with_scope(self):
        assert validator.is_valid("fix(auth): handle null token")

    def test_valid_breaking_change(self):
        assert validator.is_valid("feat(api)!: redesign response format")

    def test_invalid_unknown_type(self):
        result = validator.validate("update: something changed")
        assert not result.valid
        assert result.suggested_fix is not None

    def test_invalid_no_separator(self):
        result = validator.validate("add user login")
        assert not result.valid
        assert "chore:" in (result.suggested_fix or "")

    def test_invalid_uppercase_subject(self):
        result = validator.validate("feat: Add login page")
        assert not result.valid
        assert result.suggested_fix == "feat: add login page"

    def test_invalid_trailing_period(self):
        result = validator.validate("fix: correct null pointer.")
        assert not result.valid
        assert not (result.suggested_fix or "").endswith(".")

    def test_subject_too_long(self):
        long_msg = "feat: " + "a" * 80
        result = validator.validate(long_msg)
        assert not result.valid

    def test_all_valid_types(self):
        types = ["feat", "fix", "docs", "style", "refactor", "perf", "test", "chore", "ci", "build"]
        for t in types:
            assert validator.is_valid(f"{t}: do something"), f"Type '{t}' should be valid"

    def test_empty_message(self):
        result = validator.validate("")
        assert not result.valid


# ── GitDiffParser ─────────────────────────────────────────────────────────────

SAMPLE_DIFF = """\
diff --git a/src/auth.py b/src/auth.py
index abc1234..def5678 100644
--- a/src/auth.py
+++ b/src/auth.py
@@ -10,6 +10,10 @@ class AuthService:
     def login(self, user, password):
-        return self.db.find(user)
+        if not user or not password:
+            raise ValueError("credentials required")
+        return self.db.find(user, password)
"""

class TestGitDiffParser:

    def test_parse_from_string(self):
        parser = GitDiffParser()
        ctx = parser.parse_from_string(SAMPLE_DIFF)
        assert isinstance(ctx, DiffContext)
        assert "src/auth.py" in ctx.files_changed
        assert not ctx.is_empty

    def test_empty_diff_is_empty(self):
        parser = GitDiffParser()
        ctx = parser.parse_from_string("   ")
        assert ctx.is_empty

    def test_extract_multiple_files(self):
        diff = SAMPLE_DIFF + """
diff --git a/tests/test_auth.py b/tests/test_auth.py
index 000000..111111 100644
--- /dev/null
+++ b/tests/test_auth.py
@@ -0,0 +1,5 @@
+def test_login():
+    pass
"""
        parser = GitDiffParser()
        ctx = parser.parse_from_string(diff)
        assert len(ctx.files_changed) == 2
        assert "tests/test_auth.py" in ctx.files_changed


# ── Integration: parse → validate (no LLM) ───────────────────────────────────

class TestParseAndValidateIntegration:

    def test_flow_with_mock_message(self):
        """Simulate full flow without calling LLM."""
        parser = GitDiffParser()
        ctx = parser.parse_from_string(SAMPLE_DIFF)

        # Pretend LLM returned this
        mock_message = "fix(auth): validate credentials before db lookup"

        result = validator.validate(mock_message)
        assert result.valid
        assert result.message == mock_message

    def test_flow_with_bad_llm_output(self):
        """Validator catches bad LLM output and suggests a fix."""
        bad_message = "Updated the auth module to check credentials."
        result = validator.validate(bad_message)
        assert not result.valid
        assert result.suggested_fix is not None
        # The fix should now be valid
        fix_result = validator.validate(result.suggested_fix)
        assert fix_result.valid, f"Suggested fix '{result.suggested_fix}' should be valid"
