"""CommitSplitter — LLM-powered large diff split advisor."""
from __future__ import annotations
import os, re, json, subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple


SYSTEM_PROMPT = """\
You are an expert software engineer helping split a large git diff
into smaller, atomic commits that each represent one logical change.

Given a diff with multiple files, analyze the changes and suggest how to split them
into 2-5 separate commits. Each commit should be cohesive and independently meaningful.

Respond ONLY with valid JSON:
{
  "rationale": "One sentence explaining why this diff should be split",
  "splits": [
    {
      "commit_message": "feat(auth): add OAuth2 login endpoint",
      "files": ["src/auth/oauth.py", "src/auth/tokens.py"],
      "reason": "These files implement the core OAuth2 flow"
    }
  ]
}

Rules:
- Each commit_message must follow Conventional Commits (type: subject, max 72 chars)
- files must be exact filenames from the diff
- Aim for 2-4 splits; more than 5 is too granular
- Group by: feature vs test, frontend vs backend, new code vs refactor
"""


# ── Data classes ──────────────────────────────────────────────────────────────

@dataclass
class SplitItem:
    """One proposed atomic commit within a split plan."""
    commit_message: str
    files: List[str]
    rationale: str = ""        # per-split reason (maps to "reason" in LLM JSON)


@dataclass
class SplitPlan:
    """Full split analysis result returned by CommitSplitter.analyse()."""
    summary: str                                    # overall rationale sentence
    splits: List[SplitItem] = field(default_factory=list)
    is_valid: bool = True                           # False if LLM/parse failed
    error: str = ""                                 # error message when is_valid=False

    @classmethod
    def failure(cls, error: str) -> "SplitPlan":
        return cls(summary="", splits=[], is_valid=False, error=error)


# ── CommitSplitter ────────────────────────────────────────────────────────────

class CommitSplitter:
    def __init__(self, repo_path: str = ".",
                 model: Optional[str] = None,
                 backend: Optional[str] = None):
        self.repo_path = Path(repo_path).resolve()
        self.backend, self.model = self._resolve(backend, model)

    # ── Repo helpers ──────────────────────────────────────────────────────────

    def get_staged_files(self) -> List[str]:
        """Return list of staged file paths."""
        r = subprocess.run(
            ["git", "diff", "--cached", "--name-only"],
            cwd=self.repo_path, capture_output=True,
            text=True, encoding="utf-8", errors="replace",
        )
        return [f.strip() for f in r.stdout.splitlines() if f.strip()]

    def get_diff_stats(self) -> str:
        """Return a short summary string, e.g. '3 files changed, +120 -45'."""
        r = subprocess.run(
            ["git", "diff", "--cached", "--stat"],
            cwd=self.repo_path, capture_output=True,
            text=True, encoding="utf-8", errors="replace",
        )
        lines = r.stdout.strip().splitlines()
        return lines[-1].strip() if lines else "no stats"

    def _get_staged_diff(self) -> str:
        """Return the full staged diff text."""
        r = subprocess.run(
            ["git", "diff", "--cached"],
            cwd=self.repo_path, capture_output=True,
            text=True, encoding="utf-8", errors="replace",
        )
        return r.stdout

    # ── Primary API ───────────────────────────────────────────────────────────

    def analyse(self, files: List[str], stats: str = "") -> SplitPlan:
        """Analyse staged diff and suggest atomic commits.

        This is the primary method called by the WebUI.  It fetches the staged
        diff internally so callers only need to pass the file list and stats
        string (already available from get_staged_files / get_diff_stats).
        """
        diff_text = self._get_staged_diff()
        user_msg = (
            f"Stats: {stats}\n"
            f"Files in diff: {', '.join(files)}\n\n"
            f"Diff (truncated to 4000 chars):\n{diff_text[:4000]}"
        )
        try:
            raw = self._call_llm(user_msg)
            return self._parse(raw)
        except Exception as exc:
            return SplitPlan.failure(str(exc))

    def suggest_splits(self, diff_text: str, files: List[str]) -> SplitPlan:
        """Alternative entry point when diff text is already available."""
        user_msg = (
            f"Files in diff: {', '.join(files)}\n\n"
            f"Diff (truncated to 4000 chars):\n{diff_text[:4000]}"
        )
        try:
            raw = self._call_llm(user_msg)
            return self._parse(raw)
        except Exception as exc:
            return SplitPlan.failure(str(exc))

    def execute_split(self, split: "SplitItem | dict") -> Tuple[bool, str]:
        """Stage the files in *split* and create a commit.

        Accepts either a SplitItem dataclass or a plain dict for backward
        compatibility with older callers.
        """
        if isinstance(split, dict):
            files   = split.get("files", [])
            message = split.get("commit_message", "")
        else:
            files   = split.files
            message = split.commit_message

        if not files or not message:
            return False, "Missing files or commit_message in split plan."

        subprocess.run(["git", "reset", "HEAD"],
                       cwd=self.repo_path, capture_output=True)
        for f in files:
            r = subprocess.run(
                ["git", "add", f], cwd=self.repo_path,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            if r.returncode != 0:
                return False, f"git add {f} failed: {r.stderr}"

        r = subprocess.run(
            ["git", "commit", "-m", message], cwd=self.repo_path,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        return r.returncode == 0, r.stdout or r.stderr

    def restore_staging(self, all_files: List[str]) -> None:
        """Restore the original staging state (used on abort)."""
        subprocess.run(["git", "reset", "HEAD"], cwd=self.repo_path, capture_output=True)
        for f in all_files:
            subprocess.run(["git", "add", f], cwd=self.repo_path, capture_output=True)

    # ── LLM ──────────────────────────────────────────────────────────────────

    def _call_llm(self, user_msg: str) -> str:
        if self.backend == "openai":
            from openai import OpenAI
            r = OpenAI(
                api_key=os.getenv("OPENAI_API_KEY"),
                base_url=os.getenv("OPENAI_BASE_URL"),
            ).chat.completions.create(
                model=self.model, max_tokens=1024,
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user",   "content": user_msg}],
                response_format={"type": "json_object"},
            )
            return r.choices[0].message.content
        elif self.backend == "anthropic":
            import anthropic
            r = anthropic.Anthropic().messages.create(
                model=self.model, max_tokens=1024,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_msg}],
            )
            return r.content[0].text
        else:
            import requests
            r = requests.post(
                f"{os.getenv('OLLAMA_HOST', 'http://localhost:11434')}/api/chat",
                json={"model": self.model, "stream": False,
                      "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                   {"role": "user",   "content": user_msg}]},
                timeout=120,
            )
            return r.json()["message"]["content"]

    # ── Parsing ───────────────────────────────────────────────────────────────

    @staticmethod
    def _parse(raw: str) -> SplitPlan:
        try:
            clean = re.sub(r"```json|```", "", raw).strip()
            data  = json.loads(clean)
            splits = [
                SplitItem(
                    commit_message=s.get("commit_message", ""),
                    files=s.get("files", []),
                    rationale=s.get("reason", ""),
                )
                for s in data.get("splits", [])
            ]
            return SplitPlan(
                summary=data.get("rationale", ""),
                splits=splits,
                is_valid=True,
            )
        except Exception as exc:
            return SplitPlan.failure(f"Could not parse LLM response: {exc}")

    # ── Backend resolution ────────────────────────────────────────────────────

    def _resolve(self, backend, model):
        if backend:
            return backend, model or self._default(backend)
        b = ("anthropic" if os.getenv("ANTHROPIC_API_KEY")
             else "openai" if os.getenv("OPENAI_API_KEY") else "ollama")
        return b, model or self._default(b)

    @staticmethod
    def _default(b):
        return {"openai": "deepseek-chat",
                "anthropic": "claude-3-5-haiku-20241022",
                "ollama": "llama3"}.get(b, "deepseek-chat")
