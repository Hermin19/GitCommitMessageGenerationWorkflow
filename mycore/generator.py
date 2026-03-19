"""CommitMessageGenerator — calls an LLM to produce Conventional Commit messages."""
from __future__ import annotations
import os
from typing import List, Optional
from .schemas import DiffContext

SYSTEM_PROMPT_EN = """You are an expert software engineer writing Git commit messages.
You MUST follow the Conventional Commits specification exactly:

  <type>(<optional scope>): <subject>

STRICT Rules:
- type must be one of: feat, fix, docs, style, refactor, perf, test, chore, ci, build
- scope is optional, lowercase, e.g. (auth), (api), (ui)
- subject: imperative mood, lowercase start, no period
- subject HARD LIMIT: 50 characters maximum. Count carefully. If it exceeds 50 chars, shorten it.
- The entire commit message (type + scope + subject) MUST be under 72 characters total.
- Output ONLY the single commit message line — no explanation, no markdown, no extra text.
- If the diff touches many things, pick the MOST important change only.

Good examples:
  feat(auth): add OAuth2 login
  fix(api): handle null payment response
  refactor: extract user validation helper

Bad examples (too long):
  feat(multi): add unified repository analysis dashboard with interactive visualizations
"""

SYSTEM_PROMPT_ZH = """你是一位专业软件工程师，负责编写 Git 提交信息。
必须严格遵守 Conventional Commits 规范：

  <type>(<可选scope>): <中文描述>

严格规则：
- type 必须是以下之一：feat, fix, docs, style, refactor, perf, test, chore, ci, build
- scope 可选，小写英文，如 (auth), (api), (ui)
- 描述部分用中文，简洁明了，不加句号
- 描述部分不超过 20 个汉字
- 整条提交信息不超过 72 个字符
- 只输出提交信息本身，不要任何解释、markdown 或多余文字
- 如果改动涉及多处，只描述最重要的一处

好的示例：
  feat(auth): 新增 OAuth2 登录功能
  fix(api): 修复支付接口空响应异常
  refactor: 提取用户校验为独立函数
  feat(multi): 新增多仓库统一管理面板

错误示例（太长）：
  feat(multi): 新增支持多个仓库统一管理和对比分析的交互式可视化面板
"""

# Default to English
SYSTEM_PROMPT = SYSTEM_PROMPT_EN

USER_TEMPLATE = """Generate a commit message for the following Git diff.

Branch: {branch}
Files changed: {files}
Stats: {stats}
{developer_hint}{template_rules}{style_section}
Diff:
{diff}
"""

DEVELOPER_HINT_TEMPLATE = """
Developer's note (what they intended with this change — treat this as high-priority context):
{hint}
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
        self._language = "en"
        self._template_rules = ""
        self._user_hint = ""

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

    def set_language(self, lang: str) -> None:
        """Set message language: 'en' (default) or 'zh' (Chinese)."""
        self._language = lang

    def set_template_rules(self, rules: str) -> None:
        """Inject project-level template rules into the prompt."""
        self._template_rules = rules

    def set_user_hint(self, hint: str) -> None:
        """Inject developer's free-text intent note into the prompt."""
        self._user_hint = hint.strip()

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

        developer_hint = ""
        if self._user_hint:
            developer_hint = DEVELOPER_HINT_TEMPLATE.format(hint=self._user_hint)

        template_rules = ""
        if self._template_rules:
            template_rules = f"\nProject-specific rules (follow these in addition to the above):\n{self._template_rules}\n"

        return USER_TEMPLATE.format(
            branch=ctx.branch,
            files=", ".join(ctx.files_changed) or "unknown",
            stats=ctx.stats or "unknown",
            developer_hint=developer_hint,
            template_rules=template_rules,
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
                {"role": "system", "content": SYSTEM_PROMPT_ZH if self._language == "zh" else SYSTEM_PROMPT_EN},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response.choices[0].message.content

    def _call_anthropic(self, user_prompt: str) -> str:
        import anthropic
        client = anthropic.Anthropic()
        response = client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=SYSTEM_PROMPT_ZH if self._language == "zh" else SYSTEM_PROMPT_EN,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return response.content[0].text

    def _call_ollama(self, user_prompt: str) -> str:
        import requests
        host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
        resp = requests.post(
            f"{host}/api/chat",
            json={
                "model": self.model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT_ZH if self._language == "zh" else SYSTEM_PROMPT_EN},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]
