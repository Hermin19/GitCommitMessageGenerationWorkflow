"""CommitSplitter — LLM-powered large diff split advisor."""
from __future__ import annotations
import os, re, json, subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


SYSTEM_PROMPT = """You are an expert software engineer helping split a large git diff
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


@dataclass
class SplitPlan:
    rationale: str
    splits: List[dict] = field(default_factory=list)


class CommitSplitter:
    def __init__(self, repo_path: str = ".",
                 model: Optional[str] = None,
                 backend: Optional[str] = None):
        self.repo_path = Path(repo_path).resolve()
        self.backend, self.model = self._resolve(backend, model)

    def get_staged_files(self) -> List[str]:
        """Return list of staged file paths."""
        r = subprocess.run(
            ["git", "diff", "--cached", "--name-only"],
            cwd=self.repo_path, capture_output=True,
            text=True, encoding="utf-8", errors="replace",
        )
        return [f.strip() for f in r.stdout.splitlines() if f.strip()]

    def get_diff_stats(self) -> str:
        """Return a short human-readable stat string, e.g. '3 files, +120 -45'."""
        r = subprocess.run(
            ["git", "diff", "--cached", "--stat"],
            cwd=self.repo_path, capture_output=True,
            text=True, encoding="utf-8", errors="replace",
        )
        lines = r.stdout.strip().splitlines()
        # Last line is the summary: "3 files changed, 120 insertions(+), 45 deletions(-)"
        return lines[-1].strip() if lines else "no stats"

    def suggest_splits(self, diff_text: str, files: List[str]) -> SplitPlan:
        user_msg = (
            f"Files in diff: {', '.join(files)}\n\n"
            f"Diff (truncated to 3000 chars):\n{diff_text[:3000]}"
        )
        raw = self._call_llm(user_msg)
        return self._parse(raw)

    def execute_split(self, split: dict) -> tuple:
        files = split.get("files", [])
        message = split.get("commit_message", "")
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
        subprocess.run(["git", "reset", "HEAD"], cwd=self.repo_path, capture_output=True)
        for f in all_files:
            subprocess.run(["git", "add", f], cwd=self.repo_path, capture_output=True)

    def _call_llm(self, user_msg: str) -> str:
        if self.backend == "openai":
            from openai import OpenAI
            r = OpenAI(
                api_key=os.getenv("OPENAI_API_KEY"),
                base_url=os.getenv("OPENAI_BASE_URL"),
            ).chat.completions.create(
                model=self.model, max_tokens=1024,
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": user_msg}],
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
                f"{os.getenv('OLLAMA_HOST','http://localhost:11434')}/api/chat",
                json={"model": self.model, "stream": False,
                      "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                   {"role": "user", "content": user_msg}]},
                timeout=120,
            )
            return r.json()["message"]["content"]

    @staticmethod
    def _parse(raw: str) -> SplitPlan:
        try:
            clean = re.sub(r"```json|```", "", raw).strip()
            data = json.loads(clean)
            return SplitPlan(
                rationale=data.get("rationale", ""),
                splits=data.get("splits", []),
            )
        except Exception:
            return SplitPlan(rationale="Could not parse LLM response.", splits=[])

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
