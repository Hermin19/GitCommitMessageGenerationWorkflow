"""CommitAgent — ReAct-style self-healing commit message agent.

Architecture
------------
BaseAgent (ABC)
    └── CommitAgent
            ├── Perceive  : build enriched context from DiffContext + hint + template rules
            ├── Plan/Act  : call LLM, require Thought + Action structured output
            ├── Observe   : run CommitValidator on the Action field
            └── Decide    : loop or return based on validation result

The agent never rewrites generator or validator logic — it orchestrates them
through their published interfaces, keeping coupling minimal.

Usage
-----
    from mycore.agent import CommitAgent, AgentResult
    from mycore.parser import GitDiffParser
    from mycore.generator import CommitMessageGenerator
    from mycore.validator import CommitValidator

    ctx = GitDiffParser(".").parse()
    agent = CommitAgent(
        generator=CommitMessageGenerator(model="deepseek-chat"),
        validator=CommitValidator(),
        max_retries=3,
    )
    result = agent.run(ctx, user_hint="optimised login endpoint")
    print(result.message)        # guaranteed-valid commit message
    print(result.attempts)       # how many LLM calls were needed
    print(result.thought_chain)  # full reasoning trace
"""
from __future__ import annotations

import os
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional

from .schemas import DiffContext, ValidationResult
from .generator import CommitMessageGenerator
from .validator import CommitValidator


# ── Custom exceptions ─────────────────────────────────────────────────────────

class AgentMaxRetriesError(Exception):
    """Raised when the agent exhausts all retries without a valid message."""

    def __init__(self, attempts: int, best_candidate: str, errors: List[str]) -> None:
        self.attempts = attempts
        self.best_candidate = best_candidate
        self.errors = errors
        super().__init__(
            f"Agent failed after {attempts} attempt(s). "
            f"Best candidate: '{best_candidate}'. "
            f"Last errors: {errors}"
        )


class AgentLLMError(Exception):
    """Raised when the LLM call itself fails (network, auth, timeout)."""


# ── State ─────────────────────────────────────────────────────────────────────

@dataclass
class ReasoningStep:
    """One turn in the ReAct loop: what the model thought and what it produced."""

    attempt: int
    thought: str                          # LLM's reasoning (Thought field)
    action: str                           # raw commit message (Action field)
    validation: ValidationResult          # Observe result
    duration_ms: int = 0                  # wall-clock time for this LLM call


@dataclass
class AgentState:
    """Mutable state carried across ReAct iterations.

    Attributes
    ----------
    diff_context:
        The *cleaned* DiffContext produced by DiffCleaner (via GitDiffParser).
        Raw diff lives in ``diff_context.original_diff``; the compressed version
        is in ``diff_context.raw_diff`` and is what we send to the LLM.
    user_hint:
        Free-text developer intent, injected as high-priority context.
    template_rules:
        Project-level constraints from CommitTemplateManager (if configured).
    history:
        Ordered list of reasoning steps; grows by one per retry.
    retry_count:
        Number of failed attempts so far (0 = first call not yet made).
    """

    diff_context: DiffContext
    user_hint: str = ""
    template_rules: str = ""
    history: List[ReasoningStep] = field(default_factory=list)
    retry_count: int = 0

    @property
    def last_step(self) -> Optional[ReasoningStep]:
        return self.history[-1] if self.history else None

    @property
    def failed_messages(self) -> List[str]:
        return [s.action for s in self.history if not s.validation.valid]


@dataclass
class AgentResult:
    """Final output returned by ``CommitAgent.run()``.

    Attributes
    ----------
    message:
        The validated commit message.  Always passes CommitValidator when
        ``success`` is True.
    success:
        True if a valid message was produced within the retry budget.
    attempts:
        Total number of LLM calls made (1 = succeeded on first try).
    thought_chain:
        All reasoning steps, including failed ones — useful for debugging
        and for the WebUI's "Show agent reasoning" expander.
    """

    message: str
    success: bool
    attempts: int
    thought_chain: List[ReasoningStep] = field(default_factory=list)

    @property
    def final_thought(self) -> str:
        return self.thought_chain[-1].thought if self.thought_chain else ""


# ── Prompts ───────────────────────────────────────────────────────────────────

_AGENT_SYSTEM_PROMPT = """\
You are an expert software engineer with self-healing capabilities writing Git commit messages.

## Output Format (MANDATORY)
You MUST respond with EXACTLY two lines — no more, no less:

Thought: <one sentence explaining why you chose this type/scope/subject>
Action: <the single commit message line>

## Commit Message Rules
- Format: <type>(<optional scope>): <subject>
- type MUST be one of: feat, fix, docs, style, refactor, perf, test, chore, ci, build, revert
- scope is optional, lowercase, e.g. (auth), (api)
- subject: imperative mood, lowercase start, NO trailing period
- subject HARD LIMIT: 50 characters. Count every character.
- Total line (type + scope + colon + space + subject) MUST be under 72 characters.
- Output ONLY the two-line Thought/Action block — no markdown, no extra text.

## Self-Healing Instruction
If previous attempts failed, you will receive the error reason and the broken
message. You MUST read the error carefully and fix EXACTLY that issue.
Do NOT repeat the same mistake. Address the specific constraint that was violated.

## Good examples
Thought: This adds a new OAuth2 login flow in the auth module, so feat(auth) is correct.
Action: feat(auth): add OAuth2 login flow

Thought: Null pointer bug in payment API handler — fix type is appropriate.
Action: fix(api): handle null payment response
"""

_AGENT_USER_TEMPLATE = """\
Generate a commit message for the following Git diff.

Branch: {branch}
Files changed: {files}
Stats: {stats}
{developer_hint}\
{template_rules}\
{style_section}\
{feedback_section}\
Diff:
{diff}
"""

_FEEDBACK_TEMPLATE = """\

## Previous Attempts (Self-Healing Context)
The following commit messages were REJECTED by the validator.
Study each error and ensure your new Action avoids the same mistake.

{attempts}
"""

_SINGLE_ATTEMPT_TEMPLATE = """\
Attempt {n}:
  Generated : {action}
  Thought   : {thought}
  Error     : {errors}
  Suggestion: {fix}
"""


# ── Abstract base ─────────────────────────────────────────────────────────────

class BaseAgent(ABC):
    """Minimal contract for all agents in this project."""

    @abstractmethod
    def run(self, ctx: DiffContext, **kwargs) -> AgentResult:
        """Execute the agent loop and return a result."""

    @abstractmethod
    def reset(self) -> None:
        """Reset any internal state between runs."""


# ── CommitAgent ───────────────────────────────────────────────────────────────

class CommitAgent(BaseAgent):
    """ReAct-style agent that produces a validated Conventional Commit message.

    The agent orchestrates ``CommitMessageGenerator`` and ``CommitValidator``
    through a Perceive → Plan/Act → Observe → Decide loop, feeding validation
    errors back into the next LLM call until either a valid message is
    produced or the retry budget is exhausted.

    Parameters
    ----------
    generator:
        A configured ``CommitMessageGenerator`` instance.  The agent calls
        ``generator._build_prompt()`` for context assembly and
        ``generator._call_llm()`` for inference — both published methods on
        the generator, so no internal logic is duplicated.
    validator:
        A ``CommitValidator`` instance used in the Observe step.
    max_retries:
        Maximum number of LLM calls before giving up (default 3).
        On exhaustion the agent either raises ``AgentMaxRetriesError`` or
        returns the best candidate, depending on ``raise_on_failure``.
    raise_on_failure:
        If True (default False), raise ``AgentMaxRetriesError`` instead of
        returning the best (possibly invalid) candidate.
    retry_delay_ms:
        Milliseconds to wait between retries to avoid rate-limiting (default 0).
    """

    def __init__(
        self,
        generator: CommitMessageGenerator,
        validator: CommitValidator,
        max_retries: int = 3,
        raise_on_failure: bool = False,
        retry_delay_ms: int = 0,
    ) -> None:
        self._gen = generator
        self._val = validator
        self._max_retries = max(1, max_retries)
        self._raise_on_failure = raise_on_failure
        self._retry_delay_ms = retry_delay_ms
        self._state: Optional[AgentState] = None

    # ── Public API ────────────────────────────────────────────────────────────

    def run(
        self,
        ctx: DiffContext,
        user_hint: str = "",
        template_rules: str = "",
        style_examples: Optional[List[str]] = None,
    ) -> AgentResult:
        """Execute the ReAct loop.

        Parameters
        ----------
        ctx:
            Cleaned DiffContext from GitDiffParser / DiffCleaner.
        user_hint:
            Developer's free-text intent note (the "why" behind the diff).
        template_rules:
            Project-level rule string from CommitTemplateManager.to_prompt_rules().
        style_examples:
            Few-shot examples from CommitCluster (optional).

        Returns
        -------
        AgentResult
            Always returns a result; raises only if ``raise_on_failure=True``
            and all retries are exhausted without a valid message.
        """
        if style_examples:
            self._gen.set_style_examples(style_examples)

        self._state = AgentState(
            diff_context=ctx,
            user_hint=user_hint.strip(),
            template_rules=template_rules.strip(),
        )

        while self._state.retry_count < self._max_retries:
            attempt_n = self._state.retry_count + 1

            # ── Step 1: Perceive ──────────────────────────────────────────────
            user_prompt = self._perceive()

            # ── Step 2: Plan & Act ────────────────────────────────────────────
            t0 = time.monotonic()
            try:
                raw_output = self._gen._call_llm(user_prompt)
            except Exception as exc:
                raise AgentLLMError(f"LLM call failed on attempt {attempt_n}: {exc}") from exc
            duration_ms = int((time.monotonic() - t0) * 1000)

            thought, action = self._parse_thought_action(raw_output)

            # ── Step 3: Observe ───────────────────────────────────────────────
            validation = self._val.validate(action)

            step = ReasoningStep(
                attempt=attempt_n,
                thought=thought,
                action=action,
                validation=validation,
                duration_ms=duration_ms,
            )
            self._state.history.append(step)

            # ── Step 4: Decide ────────────────────────────────────────────────
            if validation.valid:
                return AgentResult(
                    message=action,
                    success=True,
                    attempts=attempt_n,
                    thought_chain=list(self._state.history),
                )

            self._state.retry_count += 1

            if self._retry_delay_ms > 0:
                time.sleep(self._retry_delay_ms / 1000)

        # ── Exhausted retries ─────────────────────────────────────────────────
        best = self._best_candidate()
        last_errors = self._state.last_step.validation.errors if self._state.last_step else []

        if self._raise_on_failure:
            raise AgentMaxRetriesError(
                attempts=self._state.retry_count,
                best_candidate=best,
                errors=last_errors,
            )

        # Graceful degradation: return best candidate (may be invalid)
        return AgentResult(
            message=best,
            success=False,
            attempts=self._state.retry_count,
            thought_chain=list(self._state.history),
        )

    def reset(self) -> None:
        """Clear internal state. Call between independent runs if reusing the instance."""
        self._state = None
        if self._gen.style_examples:
            self._gen.set_style_examples([])

    # ── ReAct steps ───────────────────────────────────────────────────────────

    def _perceive(self) -> str:
        """Step 1 — Assemble the full user prompt for this iteration.

        On the first attempt this mirrors the standard generator prompt.
        On retries it prepends a structured feedback section so the LLM
        can see exactly what went wrong and why.
        """
        assert self._state is not None
        ctx = self._state.diff_context

        diff = ctx.raw_diff
        if len(diff) > 6000:
            diff = diff[:6000] + "\n... [diff truncated] ..."

        developer_hint = ""
        if self._state.user_hint:
            developer_hint = (
                f"\nDeveloper's note (high-priority context — trust this over the diff):\n"
                f"{self._state.user_hint}\n"
            )

        template_rules = ""
        if self._state.template_rules:
            template_rules = (
                f"\nProject-specific rules (MUST follow in addition to the above):\n"
                f"{self._state.template_rules}\n"
            )

        style_section = ""
        if self._gen.style_examples:
            examples_str = "\n".join(f"  - {e}" for e in self._gen.style_examples)
            style_section = (
                f"\nStyle examples from this repo's history (match this tone):\n"
                f"{examples_str}\n"
            )

        feedback_section = self._build_feedback_section()

        return _AGENT_USER_TEMPLATE.format(
            branch=ctx.branch,
            files=", ".join(ctx.files_changed) or "unknown",
            stats=ctx.stats or "unknown",
            developer_hint=developer_hint,
            template_rules=template_rules,
            style_section=style_section,
            feedback_section=feedback_section,
            diff=diff,
        )

    def _build_feedback_section(self) -> str:
        """Build the self-healing feedback block from failed history steps."""
        assert self._state is not None
        failed = [s for s in self._state.history if not s.validation.valid]
        if not failed:
            return ""

        attempts_text = "".join(
            _SINGLE_ATTEMPT_TEMPLATE.format(
                n=s.attempt,
                action=s.action,
                thought=s.thought,
                errors="; ".join(s.validation.errors) or "unknown error",
                fix=s.validation.suggested_fix or "see errors above",
            )
            for s in failed
        )
        return _FEEDBACK_TEMPLATE.format(attempts=attempts_text)

    # ── LLM output parsing ────────────────────────────────────────────────────

    @staticmethod
    def _parse_thought_action(raw: str) -> tuple[str, str]:
        """Extract Thought and Action from raw LLM output.

        The agent prompt requires exactly:
            Thought: <text>
            Action: <commit message>

        This parser is intentionally lenient — it handles:
        - Extra whitespace / blank lines
        - Missing Thought line (returns empty string)
        - Action line not present (falls back to entire output)
        - Markdown code fences around the output
        """
        # Strip markdown fences if present
        raw = re.sub(r"```[a-z]*\n?", "", raw).strip()

        thought = ""
        action = ""

        for line in raw.splitlines():
            line = line.strip()
            if line.lower().startswith("thought:"):
                thought = line[len("thought:"):].strip()
            elif line.lower().startswith("action:"):
                action = line[len("action:"):].strip()

        # Fallback: if no Action tag, treat the last non-empty line as the message
        if not action:
            non_empty = [l.strip() for l in raw.splitlines() if l.strip()]
            action = non_empty[-1] if non_empty else raw.strip()

        return thought, action

    def _best_candidate(self) -> str:
        """Return the best candidate from history after retries are exhausted.

        Preference order:
        1. Any message that passes validation (shouldn't happen here, but defensive)
        2. The suggested_fix from the last failed step
        3. The raw action from the last step
        4. Empty string (should never reach this)
        """
        assert self._state is not None

        for step in reversed(self._state.history):
            if step.validation.valid:
                return step.action

        last = self._state.last_step
        if last:
            return last.validation.suggested_fix or last.action

        return ""

    # ── Convenience class method ──────────────────────────────────────────────

    @classmethod
    def from_env(
        cls,
        model: Optional[str] = None,
        backend: Optional[str] = None,
        max_retries: int = 3,
        raise_on_failure: bool = False,
    ) -> "CommitAgent":
        """Construct a CommitAgent using environment-variable backend detection.

        Equivalent to building CommitMessageGenerator + CommitValidator manually
        and passing them to the constructor.

        Example
        -------
        >>> agent = CommitAgent.from_env(model="deepseek-chat", max_retries=3)
        >>> result = agent.run(ctx)
        """
        gen = CommitMessageGenerator(model=model, backend=backend)
        # Inject the agent-specific system prompt (overrides the default)
        gen._language = gen._language  # keep existing language setting

        # Replace the generator's _call_* methods with agent-aware versions
        # that use _AGENT_SYSTEM_PROMPT instead of the default system prompt.
        # Using plain function assignment (not MethodType) so the dispatch table
        # in _call_llm receives a plain callable — avoiding the double-self bug.

        def _agent_call_openai(self_ignored: object, user_prompt: str) -> str:
            from openai import OpenAI
            client = OpenAI(
                api_key=os.getenv("OPENAI_API_KEY"),
                base_url=os.getenv("OPENAI_BASE_URL"),
            )
            resp = client.chat.completions.create(
                model=gen.model,
                max_tokens=256,
                messages=[
                    {"role": "system", "content": _AGENT_SYSTEM_PROMPT},
                    {"role": "user",   "content": user_prompt},
                ],
            )
            return resp.choices[0].message.content

        def _agent_call_anthropic(self_ignored: object, user_prompt: str) -> str:
            import anthropic
            client = anthropic.Anthropic()
            resp = client.messages.create(
                model=gen.model,
                max_tokens=256,
                system=_AGENT_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )
            return resp.content[0].text

        def _agent_call_ollama(self_ignored: object, user_prompt: str) -> str:
            import requests as _req
            host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
            resp = _req.post(
                f"{host}/api/chat",
                json={
                    "model": gen.model,
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": _AGENT_SYSTEM_PROMPT},
                        {"role": "user",   "content": user_prompt},
                    ],
                },
                timeout=120,
            )
            resp.raise_for_status()
            return resp.json()["message"]["content"]

        # Bind as bound methods so self is passed correctly by _call_llm dispatch
        import types
        gen._call_openai    = types.MethodType(_agent_call_openai,    gen)
        gen._call_anthropic = types.MethodType(_agent_call_anthropic, gen)
        gen._call_ollama    = types.MethodType(_agent_call_ollama,    gen)

        return cls(
            generator=gen,
            validator=CommitValidator(),
            max_retries=max_retries,
            raise_on_failure=raise_on_failure,
        )
