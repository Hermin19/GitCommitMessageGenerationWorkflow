"""GitHistoryQA — natural language Q&A over git commit history."""
from __future__ import annotations
import os
import json
import re
import subprocess
from pathlib import Path
from typing import List, Optional, Dict
from .schemas import QAResult, QAMessage

# ── Prompts ───────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a helpful assistant that answers questions about a Git repository's history.

You will be given:
1. A user question about the repository
2. A set of relevant commits retrieved from the history (as context)

Answer the question based on the provided commits. Be specific and reference commit hashes when relevant.
If the context doesn't contain enough information, say so honestly — do not make up commits or dates.

Keep answers concise and factual. Format lists with bullet points when listing multiple items.
"""

RETRIEVAL_PROMPT = """Given this question about a git repository, extract 3-5 search keywords
that would help find relevant commits. Focus on: file names, feature names, author names,
technical terms. Return ONLY a JSON array of strings, no explanation.

Question: {question}
"""

# ── commit record ─────────────────────────────────────────────────────────────

class CommitRecord:
    """Lightweight commit record for retrieval."""
    __slots__ = ("hash", "subject", "author", "date", "files", "body")

    def __init__(self, hash_, subject, author, date, files=None, body=""):
        self.hash = hash_
        self.subject = subject
        self.author = author
        self.date = date
        self.files = files or []
        self.body = body

    def to_context_str(self) -> str:
        files_str = ", ".join(self.files[:8]) if self.files else "unknown"
        return (
            f"[{self.hash}] {self.date} by {self.author}\n"
            f"  Message: {self.subject}\n"
            f"  Files:   {files_str}"
        )

    def searchable_text(self) -> str:
        return f"{self.subject} {self.author} {' '.join(self.files)} {self.body}".lower()


class GitHistoryQA:
    """Answer natural language questions about a git repository's history.

    Uses keyword-based retrieval (no external vector DB needed) with an
    LLM to synthesize answers from retrieved commits.

    Optional upgrade: if sentence-transformers is available, switches to
    semantic similarity retrieval for better results.
    """

    def __init__(
        self,
        repo_path: str = ".",
        model: Optional[str] = None,
        backend: Optional[str] = None,
        max_history: int = 500,
    ):
        self.repo_path = Path(repo_path).resolve()
        self.backend, self.model = self._resolve_backend(backend, model)
        self.max_history = max_history
        self._corpus: List[CommitRecord] = []
        self._conversation: List[QAMessage] = []
        self._vectors = None        # populated if sentence-transformers available

    # ── public API ────────────────────────────────────────────────────────────

    def load(self) -> "GitHistoryQA":
        """Load commit history from the repository."""
        self._corpus = self._fetch_all_commits()
        self._try_build_vectors()
        return self

    def ask(self, question: str) -> QAResult:
        """Ask a natural language question about the repository history."""
        if not self._corpus:
            self.load()

        # Retrieve relevant commits
        relevant = self._retrieve(question, top_k=12)

        # Build context
        context = "\n\n".join(c.to_context_str() for c in relevant)
        sources = [f"[{c.hash}] {c.subject}" for c in relevant]

        # Add user turn to conversation
        self._conversation.append(QAMessage(role="user", content=question))

        # Build messages with conversation history
        answer = self._call_llm(question, context)

        # Add assistant turn
        self._conversation.append(QAMessage(role="assistant", content=answer))

        return QAResult(
            answer=answer,
            sources=sources,
            conversation=list(self._conversation),
        )

    def reset_conversation(self):
        """Clear conversation history for a fresh session."""
        self._conversation = []

    def reload(self):
        """Reload corpus (call after new commits are made)."""
        self._corpus = []
        self._vectors = None
        self.load()

    @property
    def corpus_size(self) -> int:
        return len(self._corpus)

    # ── git data loading ──────────────────────────────────────────────────────

    def _run(self, *args: str) -> str:
        r = subprocess.run(
            ["git", *args], cwd=self.repo_path,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        return (r.stdout or "").strip()

    def _fetch_all_commits(self) -> List[CommitRecord]:
        """Fetch commit log with file lists."""
        # Format: hash|||subject|||author|||date
        out = self._run(
            "log", f"--max-count={self.max_history}",
            "--pretty=format:%h|||%s|||%an|||%ad",
            "--date=short",
        )
        if not out:
            return []

        records = []
        for line in out.splitlines():
            parts = line.split("|||")
            if len(parts) < 4:
                continue
            h, subject, author, date = parts[0], parts[1], parts[2], parts[3]
            records.append(CommitRecord(
                hash_=h.strip(),
                subject=subject.strip(),
                author=author.strip(),
                date=date.strip(),
            ))

        # Batch-fetch changed files for each commit
        for rec in records:
            files_out = self._run("diff-tree", "--no-commit-id", "-r",
                                  "--name-only", rec.hash)
            rec.files = [f for f in files_out.splitlines() if f][:15]

        return records

    # ── retrieval ─────────────────────────────────────────────────────────────

    def _retrieve(self, question: str, top_k: int = 12) -> List[CommitRecord]:
        """Retrieve relevant commits. Uses semantic search if available,
        otherwise falls back to keyword matching."""
        if self._vectors is not None:
            return self._semantic_retrieve(question, top_k)
        return self._keyword_retrieve(question, top_k)

    def _keyword_retrieve(self, question: str, top_k: int) -> List[CommitRecord]:
        """TF-IDF-style keyword retrieval — no dependencies needed."""
        q_words = set(re.findall(r'\w+', question.lower()))
        # Remove common stop words
        stop = {"the","a","an","is","are","was","were","what","when","who",
                "which","how","why","did","do","does","in","of","for","to",
                "and","or","with","by","that","this","have","has","had","been"}
        q_words -= stop

        scored: List[tuple] = []
        for rec in self._corpus:
            text = rec.searchable_text()
            score = sum(1 for w in q_words if w in text)
            # Bonus: exact phrase match in subject
            if any(w in rec.subject.lower() for w in q_words):
                score += 2
            if score > 0:
                scored.append((score, rec))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [r for _, r in scored[:top_k]]

    def _try_build_vectors(self):
        """Try to build semantic vectors — silently skip if deps unavailable or model unreachable."""
        try:
            from sentence_transformers import SentenceTransformer
            import numpy as np
            # Set a short timeout so network failures fail fast
            import os
            os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME",
                                  str(Path.home() / ".cache" / "sentence_transformers"))
            model = SentenceTransformer("all-MiniLM-L6-v2", local_files_only=True)
            texts = [c.searchable_text() for c in self._corpus]
            self._vectors = model.encode(texts, show_progress_bar=False)
            self._st_model = model
        except Exception:
            pass  # Keyword fallback will be used

    def _semantic_retrieve(self, question: str, top_k: int) -> List[CommitRecord]:
        """Cosine similarity retrieval using sentence-transformers."""
        import numpy as np
        q_vec = self._st_model.encode([question])
        # Cosine similarity
        norms = np.linalg.norm(self._vectors, axis=1, keepdims=True)
        normed = self._vectors / (norms + 1e-9)
        q_normed = q_vec / (np.linalg.norm(q_vec) + 1e-9)
        scores = (normed @ q_normed.T).flatten()
        top_idx = scores.argsort()[::-1][:top_k]
        return [self._corpus[i] for i in top_idx]

    # ── LLM call ─────────────────────────────────────────────────────────────

    def _call_llm(self, question: str, context: str) -> str:
        user_content = (
            f"Relevant commits from the repository:\n\n{context}\n\n"
            f"Question: {question}"
        )

        # Build messages with recent conversation history (last 6 turns)
        history = self._conversation[-6:-1]  # exclude current user turn
        messages = []
        for turn in history:
            messages.append({"role": turn.role, "content": turn.content})
        messages.append({"role": "user", "content": user_content})

        if self.backend == "openai":
            from openai import OpenAI
            client = OpenAI(
                api_key=os.getenv("OPENAI_API_KEY"),
                base_url=os.getenv("OPENAI_BASE_URL"),
            )
            r = client.chat.completions.create(
                model=self.model, max_tokens=1024,
                messages=[{"role": "system", "content": SYSTEM_PROMPT}] + messages,
            )
            return r.choices[0].message.content

        elif self.backend == "anthropic":
            import anthropic
            r = anthropic.Anthropic().messages.create(
                model=self.model, max_tokens=1024,
                system=SYSTEM_PROMPT,
                messages=messages,
            )
            return r.content[0].text

        else:
            import requests
            host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
            r = requests.post(f"{host}/api/chat", json={
                "model": self.model, "stream": False,
                "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + messages,
            }, timeout=120)
            r.raise_for_status()
            return r.json()["message"]["content"]

    # ── backend resolution ────────────────────────────────────────────────────

    def _resolve_backend(self, backend, model):
        if backend:
            return backend, model or self._default_model(backend)
        b = ("anthropic" if os.getenv("ANTHROPIC_API_KEY")
             else "openai" if os.getenv("OPENAI_API_KEY")
             else "ollama")
        return b, model or self._default_model(b)

    @staticmethod
    def _default_model(b):
        return {"openai": "deepseek-chat", "anthropic": "claude-3-5-haiku-20241022",
                "ollama": "llama3"}.get(b, "deepseek-chat")
