"""CodeReviewer — LLM-powered code review on git diffs."""
from __future__ import annotations
import os
import json
import re
from typing import List, Optional
from .schemas import DiffContext, ReviewResult, ReviewIssue

# ── Prompts ───────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a senior software engineer performing a professional code review.
Analyze the provided git diff and identify issues across these categories:

- bug: Logic errors, null pointer risks, off-by-one errors, unhandled exceptions
- security: Hardcoded secrets, SQL injection, unsafe input handling, exposed credentials
- performance: Unnecessary loops, redundant computations, memory leaks
- style: Naming conventions, dead code, commented-out code, print/debug statements left in
- todo: TODO/FIXME/HACK comments, incomplete implementations

Respond ONLY with valid JSON in this exact format (no markdown, no extra text):
{
  "summary": "One paragraph overall assessment",
  "score": <integer 0-100>,
  "approved": <true if score >= 75 and no errors>,
  "issues": [
    {
      "severity": "error|warning|info",
      "category": "bug|security|performance|style|todo",
      "file": "filename or 'general'",
      "description": "Clear description of the issue",
      "suggestion": "How to fix it"
    }
  ]
}

Score guide: 90-100 excellent, 75-89 good, 60-74 needs improvement, below 60 significant issues.
If no issues found, return an empty issues array with a high score."""

USER_TEMPLATE = """Review this git diff:

Branch: {branch}
Files changed: {files}
Stats: {stats}

Diff:
{diff}
"""


class CodeReviewer:
    """Perform LLM-powered code review on a DiffContext."""

    def __init__(
        self,
        model: Optional[str] = None,
        backend: Optional[str] = None,
    ):
        self.backend, self.model = self._resolve_backend(backend, model)

    # ── public API ────────────────────────────────────────────────────────────

    def review(self, ctx: DiffContext) -> ReviewResult:
        """Run a code review on the given diff."""
        if ctx.is_empty:
            return ReviewResult(
                summary="No changes to review.",
                issues=[],
                score=100,
                approved=True,
            )
        prompt = self._build_prompt(ctx)
        raw = self._call_llm(prompt)
        return self._parse_response(raw)

    # ── backend resolution (reuses same pattern as generator) ────────────────

    def _resolve_backend(self, backend, model):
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

    # ── prompt ────────────────────────────────────────────────────────────────

    @staticmethod
    def _build_prompt(ctx: DiffContext) -> str:
        diff = ctx.raw_diff
        if len(diff) > 8000:
            diff = diff[:8000] + "\n... [diff truncated] ..."
        return USER_TEMPLATE.format(
            branch=ctx.branch,
            files=", ".join(ctx.files_changed) or "unknown",
            stats=ctx.stats or "unknown",
            diff=diff,
        )

    # ── LLM call ─────────────────────────────────────────────────────────────

    def _call_llm(self, prompt: str) -> str:
        dispatch = {
            "openai": self._call_openai,
            "anthropic": self._call_anthropic,
            "ollama": self._call_ollama,
        }
        fn = dispatch.get(self.backend)
        if not fn:
            raise ValueError(f"Unknown backend: {self.backend}")
        return fn(prompt)

    def _call_openai(self, prompt: str) -> str:
        from openai import OpenAI
        client = OpenAI(
            api_key=os.getenv("OPENAI_API_KEY"),
            base_url=os.getenv("OPENAI_BASE_URL"),
        )
        resp = client.chat.completions.create(
            model=self.model,
            max_tokens=2048,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
        )
        return resp.choices[0].message.content

    def _call_anthropic(self, prompt: str) -> str:
        import anthropic
        client = anthropic.Anthropic()
        resp = client.messages.create(
            model=self.model,
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        return resp.content[0].text

    def _call_ollama(self, prompt: str) -> str:
        import requests
        host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        resp = requests.post(
            f"{host}/api/chat",
            json={
                "model": self.model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]

    # ── response parser ───────────────────────────────────────────────────────

    @staticmethod
    def _parse_response(raw: str) -> ReviewResult:
        """Parse LLM JSON response into ReviewResult, with fallback."""
        try:
            # Strip markdown fences if present
            clean = re.sub(r"```json|```", "", raw).strip()
            data = json.loads(clean)

            issues = [
                ReviewIssue(
                    severity=i.get("severity", "warning"),
                    category=i.get("category", "style"),
                    file=i.get("file", "general"),
                    description=i.get("description", ""),
                    suggestion=i.get("suggestion", ""),
                )
                for i in data.get("issues", [])
            ]

            return ReviewResult(
                summary=data.get("summary", "Review completed."),
                issues=issues,
                score=int(data.get("score", 70)),
                approved=bool(data.get("approved", False)),
            )

        except (json.JSONDecodeError, KeyError, ValueError):
            # Graceful fallback: return raw text as summary
            return ReviewResult(
                summary=raw[:500] if raw else "Review failed to parse.",
                issues=[],
                score=0,
                approved=False,
            )
