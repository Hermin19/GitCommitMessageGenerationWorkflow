"""BranchAdvisor — suggest branch names from task description."""
from __future__ import annotations
import os, re, json
from typing import List, Optional
from pathlib import Path

SYSTEM_PROMPT = """You are a Git branch naming expert.
Given a task description, generate 3 branch name suggestions following these rules:

- Format: <type>/<short-description>
- Types: feat, fix, hotfix, docs, refactor, test, chore, release
- short-description: lowercase, hyphens only, max 30 chars, no special chars
- Be concise and descriptive

Respond ONLY with valid JSON array of 3 strings. No explanation, no markdown.
Example: ["feat/add-oauth2-login", "feat/oauth2-authentication", "feat/user-login-flow"]
"""


class BranchAdvisor:
    def __init__(self, model: Optional[str] = None, backend: Optional[str] = None):
        self.backend, self.model = self._resolve(backend, model)

    def suggest(self, task_description: str) -> List[str]:
        raw = self._call_llm(task_description)
        return self._parse(raw)

    def _call_llm(self, prompt: str) -> str:
        if self.backend == "openai":
            from openai import OpenAI
            r = OpenAI(api_key=os.getenv("OPENAI_API_KEY"),
                       base_url=os.getenv("OPENAI_BASE_URL")
                       ).chat.completions.create(
                model=self.model, max_tokens=200,
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": f"Task: {prompt}"}],
                response_format={"type": "json_object"},
            )
            return r.choices[0].message.content
        elif self.backend == "anthropic":
            import anthropic
            r = anthropic.Anthropic().messages.create(
                model=self.model, max_tokens=200,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": f"Task: {prompt}"}],
            )
            return r.content[0].text
        else:
            import requests
            r = requests.post(
                f"{os.getenv('OLLAMA_HOST','http://localhost:11434')}/api/chat",
                json={"model": self.model, "stream": False,
                      "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                   {"role": "user", "content": f"Task: {prompt}"}]},
                timeout=60,
            )
            return r.json()["message"]["content"]

    @staticmethod
    def _parse(raw: str) -> List[str]:
        try:
            clean = re.sub(r"```json|```", "", raw).strip()
            data = json.loads(clean)
            # handle both ["a","b","c"] and {"branches": [...]}
            if isinstance(data, list):
                return [str(x) for x in data[:3]]
            for v in data.values():
                if isinstance(v, list):
                    return [str(x) for x in v[:3]]
        except Exception:
            pass
        # fallback: extract anything looking like a branch name
        found = re.findall(r'[\w-]+/[\w-]+', raw)
        return found[:3] if found else ["feat/new-feature"]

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
