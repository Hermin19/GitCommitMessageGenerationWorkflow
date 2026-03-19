"""HookManager — install / remove git hooks that enforce commit message rules."""
from __future__ import annotations
import os
import stat
from pathlib import Path
from typing import Optional

# ── commit-msg hook script template ───────────────────────────────────────────
# Written into .git/hooks/commit-msg
# Uses the same Python interpreter that runs the project, with PYTHONPATH=<repo>
_COMMIT_MSG_HOOK = '''\
#!/bin/sh
# GitCMGhelper — commit-msg hook
# Auto-installed by HookManager. Do not edit manually.
COMMIT_MSG_FILE="$1"
COMMIT_MSG=$(cat "$COMMIT_MSG_FILE")

# Skip merge / fixup / squash commits
case "$COMMIT_MSG" in
  Merge*|fixup!*|squash!*) exit 0 ;;
esac

REPO_ROOT="$(git rev-parse --show-toplevel)"
PYTHONPATH="$REPO_ROOT" {python} -c "
import sys
sys.path.insert(0, '$REPO_ROOT')
from mycore.validator import CommitValidator
msg = open(sys.argv[1], encoding='utf-8', errors='replace').read().strip()
result = CommitValidator().validate(msg)
if not result.valid:
    print('[GitCMGhelper] Commit message rejected:')
    print('  ' + result.error)
    if result.suggested_fix:
        print('  Suggested fix: ' + result.suggested_fix)
    sys.exit(1)
" "$COMMIT_MSG_FILE"
'''

# ── pre-commit hook script template ───────────────────────────────────────────
_PRE_COMMIT_HOOK = '''\
#!/bin/sh
# GitCMGhelper — pre-commit hook (diff size warning)
# Auto-installed by HookManager. Do not edit manually.

REPO_ROOT="$(git rev-parse --show-toplevel)"
PYTHONPATH="$REPO_ROOT" {python} -c "
import sys, subprocess
sys.path.insert(0, '$REPO_ROOT')
diff = subprocess.run(
    ['git', 'diff', '--cached'],
    capture_output=True, text=True, encoding='utf-8', errors='replace'
).stdout
tokens = len(diff) // 4
if tokens > 6000:
    print(f'[GitCMGhelper] Warning: staged diff is very large (~{{tokens}} tokens).')
    print('  Consider splitting into smaller commits (git add -p).')
    # Warning only — do not block commit
"
'''


class HookStatus:
    """Result of a hook install / remove / inspect operation."""
    def __init__(self, hook: str, installed: bool,
                 path: Optional[Path] = None, message: str = ""):
        self.hook      = hook
        self.installed = installed
        self.path      = path
        self.message   = message

    def __repr__(self) -> str:
        state = "installed" if self.installed else "not installed"
        return f"<HookStatus {self.hook}: {state}>"


class HookManager:
    """Install and manage git hooks for a repository.

    Supported hooks
    ---------------
    commit-msg  — validates Conventional Commits format, blocks bad messages
    pre-commit  — warns when staged diff is very large (>6000 tokens)
    """

    SUPPORTED_HOOKS = ("commit-msg", "pre-commit")
    _MARKER = "# GitCMGhelper"   # used to detect our hooks vs foreign ones

    def __init__(self, repo_path: str = "."):
        self.repo_path = Path(repo_path).resolve()
        self.hooks_dir = self.repo_path / ".git" / "hooks"

    # ── public API ────────────────────────────────────────────────────────────

    def install(self, hook: str = "commit-msg") -> HookStatus:
        """Write the hook script and make it executable.

        If a foreign hook already exists (not written by us), the install is
        refused and an error message is returned so the caller can warn the user.
        """
        self._ensure_hooks_dir()
        path = self.hooks_dir / hook
        python = self._python_executable()

        # Refuse to overwrite a foreign hook silently
        if path.exists() and not self._is_ours(path):
            return HookStatus(
                hook, False, path,
                f"A hook already exists at {path} and was not written by GitCMGhelper. "
                "Remove it manually first, or use install(force=True)."
            )

        script = self._script(hook).format(python=python)
        path.write_text(script, encoding="utf-8")
        # chmod +x
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return HookStatus(hook, True, path, f"Installed {hook} hook at {path}")

    def install_force(self, hook: str = "commit-msg") -> HookStatus:
        """Install even if a foreign hook exists (backs it up as <hook>.bak)."""
        self._ensure_hooks_dir()
        path = self.hooks_dir / hook
        if path.exists() and not self._is_ours(path):
            bak = path.with_suffix(".bak")
            path.rename(bak)
        return self.install(hook)

    def remove(self, hook: str = "commit-msg") -> HookStatus:
        """Remove our hook. Does nothing if hook was written by someone else."""
        path = self.hooks_dir / hook
        if not path.exists():
            return HookStatus(hook, False, path, "Hook not found.")
        if not self._is_ours(path):
            return HookStatus(hook, False, path,
                              "Hook was not written by GitCMGhelper — not removing.")
        path.unlink()
        return HookStatus(hook, False, path, f"Removed {hook} hook.")

    def status(self, hook: str = "commit-msg") -> HookStatus:
        """Return whether our hook is currently installed."""
        path = self.hooks_dir / hook
        if not path.exists():
            return HookStatus(hook, False, path, "Not installed.")
        if self._is_ours(path):
            return HookStatus(hook, True, path, "Installed by GitCMGhelper.")
        return HookStatus(hook, False, path,
                          "A foreign hook exists (not written by GitCMGhelper).")

    def status_all(self) -> dict[str, HookStatus]:
        """Return status for all supported hooks."""
        return {h: self.status(h) for h in self.SUPPORTED_HOOKS}

    # ── internals ─────────────────────────────────────────────────────────────

    def _ensure_hooks_dir(self) -> None:
        if not self.hooks_dir.exists():
            raise FileNotFoundError(
                f"No .git/hooks directory found at {self.hooks_dir}. "
                "Is this a git repository?"
            )

    def _is_ours(self, path: Path) -> bool:
        try:
            return self._MARKER in path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return False

    @staticmethod
    def _python_executable() -> str:
        """Return a portable python command for the hook script."""
        import sys
        exe = sys.executable.replace("\\", "/")   # forward slashes for sh
        return exe

    @staticmethod
    def _script(hook: str) -> str:
        scripts = {
            "commit-msg": _COMMIT_MSG_HOOK,
            "pre-commit": _PRE_COMMIT_HOOK,
        }
        if hook not in scripts:
            raise ValueError(f"Unsupported hook: {hook}. "
                             f"Choose from: {list(scripts)}")
        return scripts[hook]
