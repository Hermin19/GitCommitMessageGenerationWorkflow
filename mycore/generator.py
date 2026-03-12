"""CommitMessageGenerator — calls an LLM to produce Conventional Commit messages."""
from __future__ import annotations
import os
from typing import List, Optional
from .schemas import DiffContext

SYSTEM_PROMPT = """You are an expert software engineer writing Git commit messages.
You MUST follow the Conventional Commits specification exactly:

  <type>(<optional scope>): <subject>

Rules:
- type must be one of: feat, fix, docs, style, refactor, perf, test, chore, ci, build
- scope is optional, lowercase, e.g. (auth), (api), (ui)
- subject: imperative mood, lowercase start, no period, max 100 chars
- Output ONLY the commit message — no explanation, no markdown, no extra text.

Examples:
  feat(auth): add OAuth2 login flow
  fix(api): handle null response from payment gateway
  refactor: extract user validation into helper function
"""

USER_TEMPLATE = """Generate a commit message for the following Git diff.

Branch: {branch}
Files changed: {files}
Stats: {stats}
{style_section}
Diff:
{diff}
"""

STYLE_SECTION_TEMPLATE = """
Style examples from this repo's history (match this tone and format):
{examples}
"""


class CommitMessageGenerator:
    """Generate commit messages using an LLM backend.

    Supported backends (auto-detected from environment):
      - OpenAI  (OPENAI_API_KEY)  — also works for DeepSeek via OPENAI_BASE_URL
      - Anthropic  (ANTHROPIC_API_KEY)
      - Ollama  (local, no key needed)
    """

    def __init__(
        self,
        model: Optional[str] = None,
        backend: Optional[str] = None,
        max_tokens: int = 128,
        style_examples: Optional[List[str]] = None,
    ):
        self.max_tokens = max_tokens
        self.style_examples: List[str] = style_examples or []
        self.backend, self.model = self._resolve_backend(backend, model)

    # ── public API ────────────────────────────────────────────────────────────

    def generate(self, ctx: DiffContext) -> str:
        if ctx.is_empty:
            raise ValueError("Diff is empty — nothing to commit.")
        prompt = self._build_prompt(ctx)
        return self._call_llm(prompt).strip()

    def generate_candidates(self, ctx: DiffContext, k: int = 3) -> List[str]:
        return [self.generate(ctx) for _ in range(k)]

    def set_style_examples(self, examples: List[str]) -> None:
        """Inject commit style examples (from CommitCluster) into the prompt."""
        self.style_examples = examples

    # ── backend resolution ────────────────────────────────────────────────────

    def _resolve_backend(self, backend: Optional[str], model: Optional[str]):
        if backend:
            return backend, model or self._default_model(backend)
        if os.getenv("ANTHROPIC_API_KEY"):
            b = "anthropic"
        elif os.getenv("OPENAI_API_KEY"):
            b = "openai"
        else:
            b = "ollama"
        return b, model or self._default_model(b)

    @staticmethod
    def _default_model(backend: str) -> str:
        return {
            "openai": "deepseek-chat",
            "anthropic": "claude-3-5-haiku-20241022",
            "ollama": "llama3",
        }.get(backend, "deepseek-chat")

    # ── prompt builder ────────────────────────────────────────────────────────

    def _build_prompt(self, ctx: DiffContext) -> str:
        diff = ctx.raw_diff
        if len(diff) > 6000:
            diff = diff[:6000] + "\n... [diff truncated] ..."

        style_section = ""
        if self.style_examples:
            examples_str = "\n".join(f"  - {e}" for e in self.style_examples)
            style_section = STYLE_SECTION_TEMPLATE.format(examples=examples_str)

        return USER_TEMPLATE.format(
            branch=ctx.branch,
            files=", ".join(ctx.files_changed) or "unknown",
            stats=ctx.stats or "unknown",
            style_section=style_section,
            diff=diff,
        )

    # ── LLM call dispatch ─────────────────────────────────────────────────────

    def _call_llm(self, user_prompt: str) -> str:
        dispatch = {
            "openai": self._call_openai,
            "anthropic": self._call_anthropic,
            "ollama": self._call_ollama,
        }
        fn = dispatch.get(self.backend)
        if not fn:
            raise ValueError(f"Unknown backend: {self.backend}")
        return fn(user_prompt)

    def _call_openai(self, user_prompt: str) -> str:
        from openai import OpenAI
        base_url = os.getenv("OPENAI_BASE_URL", None)
        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), base_url=base_url)
        response = client.chat.completions.create(
            model=self.model,
            max_tokens=self.max_tokens,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content

    # def _call_anthropic(self, user_prompt: str) -> str:
    #     import anthropic
    #     client = anthropic.Anthropic()
    #     response = client.messages.create(
    #         model=self.model,
    #         max_tokens=self.max_tokens,
    #         system=SYSTEM_PROMPT,
    #         messages=[{"role": "user", "content": user_prompt}],
    #     )
    #     return response.content[0].text

    def _call_ollama(self, user_prompt: str) -> str:
        import requests
        host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        resp = requests.post(
            f"{host}/api/chat",
            json={
                "model": self.model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]
