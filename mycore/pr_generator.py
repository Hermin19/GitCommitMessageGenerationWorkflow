"""PRDescriptionGenerator — generate Pull Request descriptions from commit ranges."""
from __future__ import annotations
import os
import json
import re
import subprocess
from pathlib import Path
from typing import List, Optional
from .schemas import PRDescription, ChangelogEntry
from .changelog import ChangelogGenerator, _CC_RE

SYSTEM_PROMPT = """You are a senior software engineer writing a Pull Request description.
Given a list of commits and their diff summary, produce a clear, professional PR description.

Respond ONLY with valid JSON in this exact format (no markdown, no extra text):
{
  "title": "Short PR title in imperative mood, max 72 chars",
  "summary": "One sentence describing the overall purpose of this PR",
  "changes": [
    "Specific change description 1",
    "Specific change description 2"
  ],
  "affected_areas": ["module or file area 1", "module or file area 2"],
  "test_suggestions": [
    "What reviewers should test or verify"
  ],
  "breaking": false
}

Rules:
- Title should read like a commit subject: imperative, concise
- Changes should be concrete, not vague ("add X" not "some improvements")
- affected_areas: list the key modules, files, or subsystems touched
- test_suggestions: practical things a reviewer should verify
- breaking: true only if any commit contains breaking changes
"""

USER_TEMPLATE = """Generate a Pull Request description for these commits:

Branch: {branch}
Commit range: {commit_range}
Total commits: {count}

Commits:
{commits}

Files changed:
{files}
"""


class PRDescriptionGenerator:
    """Generate Pull Request descriptions from a range of commits."""

    def __init__(
        self,
        repo_path: str = ".",
        model: Optional[str] = None,
        backend: Optional[str] = None,
    ):
        self.repo_path = Path(repo_path).resolve()
        self.backend, self.model = self._resolve_backend(backend, model)
        self._changelog_gen = ChangelogGenerator(repo_path)

    # ── public API ────────────────────────────────────────────────────────────

    def generate(
        self,
        since: Optional[str] = None,
        until: Optional[str] = None,
        max_commits: int = 50,
    ) -> PRDescription:
        """Generate a PR description for the given commit range.

        Args:
            since: base branch or tag (e.g. 'main', 'v1.0.0'). None = last 20 commits
            until: head ref (default HEAD)
            max_commits: cap on commits to include
        """
        commits = self._fetch_commits(since, until, max_commits)
        if not commits:
            return PRDescription(
                title="No commits found",
                body="",
                summary="No commits found in the specified range.",
                changes=[],
                affected_areas=[],
                test_suggestions=[],
            )

        files = self._changed_files(since, until)
        branch = self._current_branch()
        commit_range = f"{since}..{until or 'HEAD'}" if since else f"last {len(commits)} commits"

        prompt = self._build_prompt(branch, commit_range, commits, files)
        raw = self._call_llm(prompt)
        return self._parse_response(raw, commits)

    # ── git helpers ───────────────────────────────────────────────────────────

    def _run(self, *args: str) -> str:
        r = subprocess.run(
            ["git", *args], cwd=self.repo_path,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        return (r.stdout or "").strip()

    def _fetch_commits(self, since, until, max_count) -> List[ChangelogEntry]:
        rev_range = ""
        if since and until:
            rev_range = f"{since}..{until}"
        elif since:
            rev_range = f"{since}..HEAD"

        cmd = ["log", f"--max-count={max_count}", "--pretty=format:%h|||%s"]
        if rev_range:
            cmd.append(rev_range)

        out = self._run(*cmd)
        if not out:
            return []

        entries = []
        for line in out.splitlines():
            if "|||" not in line:
                continue
            h, m = line.split("|||", 1)
            entry = ChangelogGenerator._parse_commit(h.strip(), m.strip())
            if entry:
                entries.append(entry)
        return entries

    def _changed_files(self, since, until) -> List[str]:
        if since:
            ref = f"{since}..{until or 'HEAD'}"
            out = self._run("diff", "--name-only", ref)
        else:
            out = self._run("diff", "--name-only", "HEAD~1", "HEAD")
        return [f for f in out.splitlines() if f][:30]  # cap at 30

    def _current_branch(self) -> str:
        return self._run("rev-parse", "--abbrev-ref", "HEAD") or "unknown"

    # ── prompt ────────────────────────────────────────────────────────────────

    @staticmethod
    def _build_prompt(
        branch: str,
        commit_range: str,
        commits: List[ChangelogEntry],
        files: List[str],
    ) -> str:
        commit_lines = "\n".join(
            f"  [{e.commit_hash}] {e.raw_message or e.subject}"
            + (" (BREAKING)" if e.breaking else "")
            for e in commits
        )
        files_str = "\n".join(f"  {f}" for f in files) or "  (unavailable)"
        return USER_TEMPLATE.format(
            branch=branch,
            commit_range=commit_range,
            count=len(commits),
            commits=commit_lines,
            files=files_str,
        )

    # ── LLM call ─────────────────────────────────────────────────────────────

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
    def _default_model(b):
        return {"openai": "deepseek-chat", "anthropic": "claude-3-5-haiku-20241022",
                "ollama": "llama3"}.get(b, "deepseek-chat")

    def _call_llm(self, prompt: str) -> str:
        if self.backend == "openai":
            from openai import OpenAI
            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"),
                            base_url=os.getenv("OPENAI_BASE_URL"))
            r = client.chat.completions.create(
                model=self.model, max_tokens=1024,
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
            )
            return r.choices[0].message.content
        elif self.backend == "anthropic":
            import anthropic
            r = anthropic.Anthropic().messages.create(
                model=self.model, max_tokens=1024,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
            return r.content[0].text
        else:
            import requests
            host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
            r = requests.post(f"{host}/api/chat", json={
                "model": self.model, "stream": False,
                "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                              {"role": "user", "content": prompt}],
            }, timeout=120)
            r.raise_for_status()
            return r.json()["message"]["content"]

    # ── response parser ───────────────────────────────────────────────────────

    @staticmethod
    def _parse_response(raw: str, commits: List[ChangelogEntry]) -> PRDescription:
        try:
            clean = re.sub(r"```json|```", "", raw).strip()
            data = json.loads(clean)

            # Build full markdown body
            title = data.get("title", "")
            summary = data.get("summary", "")
            changes = data.get("changes", [])
            areas = data.get("affected_areas", [])
            tests = data.get("test_suggestions", [])
            breaking = data.get("breaking", False)

            lines = [f"## {title}", "", f"> {summary}", ""]

            if breaking:
                lines += ["⚠️ **This PR contains breaking changes.**", ""]

            if changes:
                lines += ["### Changes", ""]
                lines += [f"- {c}" for c in changes]
                lines += [""]

            if areas:
                lines += ["### Affected Areas", ""]
                lines += [f"- `{a}`" for a in areas]
                lines += [""]

            if tests:
                lines += ["### Testing Checklist", ""]
                lines += [f"- [ ] {t}" for t in tests]
                lines += [""]

            lines += [f"*{len(commits)} commit(s) included in this PR.*"]

            return PRDescription(
                title=title,
                body="\n".join(lines),
                summary=summary,
                changes=changes,
                affected_areas=areas,
                test_suggestions=tests,
                breaking=breaking,
                commit_count=len(commits),
            )
        except (json.JSONDecodeError, KeyError):
            return PRDescription(
                title="PR Description",
                body=raw[:1000],
                summary=raw[:200],
                changes=[],
                affected_areas=[],
                test_suggestions=[],
                commit_count=len(commits),
            )
