"""CommitReverter — explain commit impact and generate revert message."""
from __future__ import annotations
import os, re, json, subprocess
from dataclasses import dataclass, field
from typing import List, Optional
from pathlib import Path

SYSTEM_PROMPT = """You are a senior software engineer analyzing a git commit to be reverted.
Given commit details (message, changed files, diff summary), produce:

1. A plain-language impact analysis: what will BREAK or CHANGE if this commit is reverted
2. A proper revert commit message following Conventional Commits

Respond ONLY with valid JSON:
{
  "impact_summary": "One sentence: what this commit did",
  "risks": ["risk 1", "risk 2"],
  "affected_areas": ["module or file area"],
  "revert_message": "revert(scope): revert <original subject>"
}
"""


@dataclass
class RevertAnalysis:
    commit_hash: str
    original_message: str
    impact_summary: str
    risks: List[str] = field(default_factory=list)
    affected_areas: List[str] = field(default_factory=list)
    revert_message: str = ""


class CommitReverter:
    def __init__(self, repo_path: str = ".",
                 model: Optional[str] = None,
                 backend: Optional[str] = None):
        self.repo_path = Path(repo_path).resolve()
        self.backend, self.model = self._resolve(backend, model)

    # ── public API ────────────────────────────────────────────────────────────

    def list_commits(self, max_count: int = 20) -> List[dict]:
        """Return recent commits as list of dicts."""
        out = self._run(
            "log", f"--max-count={max_count}",
            "--pretty=format:%h|||%s|||%an|||%ad", "--date=short",
        )
        result = []
        for line in out.splitlines():
            parts = line.split("|||")
            if len(parts) == 4:
                result.append({"hash": parts[0], "subject": parts[1],
                                "author": parts[2], "date": parts[3]})
        return result

    def analyse(self, commit_hash: str) -> RevertAnalysis:
        """LLM-analyse impact of reverting a commit."""
        info = self._commit_info(commit_hash)
        raw  = self._call_llm(info)
        return self._parse(raw, commit_hash, info["subject"])

    def revert(self, commit_hash: str, message: str) -> tuple[bool, str]:
        """Execute git revert --no-commit, then commit with custom message."""
        # Stage the revert
        r1 = subprocess.run(
            ["git", "revert", "--no-commit", commit_hash],
            cwd=self.repo_path,
            capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
        if r1.returncode != 0:
            return False, r1.stderr

        # Commit with the generated message
        r2 = subprocess.run(
            ["git", "commit", "-m", message],
            cwd=self.repo_path,
            capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
        return r2.returncode == 0, r2.stdout or r2.stderr

    def abort_revert(self) -> None:
        """Abort a staged revert (git revert --abort)."""
        subprocess.run(["git", "revert", "--abort"],
                       cwd=self.repo_path, capture_output=True)
        subprocess.run(["git", "checkout", "--", "."],
                       cwd=self.repo_path, capture_output=True)

    # ── git helpers ───────────────────────────────────────────────────────────

    def _run(self, *args: str) -> str:
        r = subprocess.run(
            ["git", *args], cwd=self.repo_path,
            capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
        return (r.stdout or "").strip()

    def _commit_info(self, commit_hash: str) -> dict:
        subject  = self._run("log", "-1", "--pretty=format:%s", commit_hash)
        author   = self._run("log", "-1", "--pretty=format:%an", commit_hash)
        date     = self._run("log", "-1", "--pretty=format:%ad", "--date=short", commit_hash)
        files    = self._run("diff-tree", "--no-commit-id", "-r",
                             "--name-only", commit_hash).splitlines()
        stat     = self._run("diff-tree", "--no-commit-id", "-r",
                             "--stat", commit_hash)
        return {"hash": commit_hash, "subject": subject,
                "author": author, "date": date,
                "files": files[:20], "stat": stat[:500]}

    # ── LLM ──────────────────────────────────────────────────────────────────

    def _call_llm(self, info: dict) -> str:
        user_msg = (
            f"Commit: {info['hash']} — {info['subject']}\n"
            f"Author: {info['author']}  Date: {info['date']}\n"
            f"Files changed: {', '.join(info['files'][:10])}\n"
            f"Stats: {info['stat']}"
        )
        if self.backend == "openai":
            from openai import OpenAI
            r = OpenAI(api_key=os.getenv("OPENAI_API_KEY"),
                       base_url=os.getenv("OPENAI_BASE_URL")
                       ).chat.completions.create(
                model=self.model, max_tokens=512,
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": user_msg}],
                response_format={"type": "json_object"},
            )
            return r.choices[0].message.content
        elif self.backend == "anthropic":
            import anthropic
            r = anthropic.Anthropic().messages.create(
                model=self.model, max_tokens=512,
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
    def _parse(raw: str, commit_hash: str, original_msg: str) -> RevertAnalysis:
        try:
            clean = re.sub(r"```json|```", "", raw).strip()
            data  = json.loads(clean)
            return RevertAnalysis(
                commit_hash=commit_hash,
                original_message=original_msg,
                impact_summary=data.get("impact_summary", ""),
                risks=data.get("risks", []),
                affected_areas=data.get("affected_areas", []),
                revert_message=data.get("revert_message",
                                        f"revert: revert {original_msg[:50]}"),
            )
        except Exception:
            return RevertAnalysis(
                commit_hash=commit_hash,
                original_message=original_msg,
                impact_summary=raw[:200],
                revert_message=f"revert: revert {original_msg[:50]}",
            )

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
