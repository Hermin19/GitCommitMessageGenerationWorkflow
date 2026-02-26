"""CommitCluster — semantic clustering of git commit history."""
from __future__ import annotations
import re
from typing import List, Optional, Dict
from .schemas import ClusterResult


class CommitCluster:
    """Cluster commit messages semantically to extract style patterns.

    Uses sentence-transformers for embeddings and KMeans for clustering.
    Falls back to keyword-based grouping if dependencies are unavailable.
    """

    def __init__(self, n_clusters: Optional[int] = None):
        self.n_clusters = n_clusters  # None = auto-detect via elbow
        self._labels: List[int] = []
        self._messages: List[str] = []
        self._vectors = None
        self._km = None

    # ── public API ────────────────────────────────────────────────────────────

    def fit(self, messages: List[str]) -> "CommitCluster":
        """Fit the cluster model on a list of commit messages."""
        self._messages = [m.strip() for m in messages if m.strip()]
        if len(self._messages) < 2:
            self._labels = [0] * len(self._messages)
            return self

        try:
            self._fit_semantic()
        except ImportError:
            self._fit_keyword_fallback()

        return self

    def get_result(self) -> ClusterResult:
        """Return the full clustering result."""
        unique_labels = sorted(set(self._labels))
        n = len(unique_labels)

        # Representative: message closest to cluster center (or first match)
        representatives = []
        cluster_names: Dict[int, str] = {}

        for label in unique_labels:
            members = [m for m, l in zip(self._messages, self._labels) if l == label]
            rep = self._pick_representative(members)
            representatives.append(rep)
            cluster_names[label] = self._infer_cluster_name(members)

        style_summary = self._build_style_summary(cluster_names, representatives)

        return ClusterResult(
            labels=self._labels,
            representatives=representatives,
            cluster_names=cluster_names,
            n_clusters=n,
            style_summary=style_summary,
        )

    def get_style_examples(self, n: int = 5) -> List[str]:
        """Return n representative commit messages for LLM style injection."""
        result = self.get_result()
        # Pick the best spread: one per cluster, then fill up
        examples = list(result.representatives)
        remaining = [m for m, l in zip(self._messages, self._labels)
                     if m not in examples]
        examples += remaining
        return examples[:n]

    # ── semantic clustering (requires sentence-transformers + sklearn) ────────

    def _fit_semantic(self) -> None:
        from sentence_transformers import SentenceTransformer
        from sklearn.cluster import KMeans
        import numpy as np

        model = SentenceTransformer("all-MiniLM-L6-v2")
        self._vectors = model.encode(self._messages)

        k = self.n_clusters or self._elbow_k(self._vectors)
        k = min(k, len(self._messages))

        km = KMeans(n_clusters=k, random_state=42, n_init="auto")
        km.fit(self._vectors)
        self._labels = km.labels_.tolist()
        self._km = km

    def _elbow_k(self, vectors, max_k: int = 8) -> int:
        """Simple elbow method to pick k."""
        from sklearn.cluster import KMeans
        import numpy as np

        max_k = min(max_k, len(vectors) - 1)
        if max_k < 2:
            return 1

        inertias = []
        ks = range(2, max_k + 1)
        for k in ks:
            km = KMeans(n_clusters=k, random_state=42, n_init="auto")
            km.fit(vectors)
            inertias.append(km.inertia_)

        # Find biggest drop (elbow)
        diffs = [inertias[i] - inertias[i + 1] for i in range(len(inertias) - 1)]
        best_idx = diffs.index(max(diffs)) if diffs else 0
        return list(ks)[best_idx]

    def _pick_representative(self, members: List[str]) -> str:
        """Pick the shortest, most conventional-looking message."""
        conventional = [m for m in members if re.match(r"^\w+(\(\w+\))?!?: ", m)]
        pool = conventional or members
        return min(pool, key=len)

    # ── keyword fallback (no ML deps needed) ─────────────────────────────────

    def _fit_keyword_fallback(self) -> None:
        """Group by Conventional Commit type prefix."""
        TYPE_RE = re.compile(r"^(\w+)[\(:]")
        groups: Dict[str, int] = {}
        labels = []
        counter = 0

        for msg in self._messages:
            m = TYPE_RE.match(msg)
            key = m.group(1).lower() if m else "other"
            if key not in groups:
                groups[key] = counter
                counter += 1
            labels.append(groups[key])

        self._labels = labels

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _infer_cluster_name(members: List[str]) -> str:
        """Infer a cluster label from the most common commit type."""
        TYPE_RE = re.compile(r"^(\w+)[\(:]")
        types = []
        for m in members:
            match = TYPE_RE.match(m)
            if match:
                types.append(match.group(1).lower())
        if not types:
            return "misc"
        return max(set(types), key=types.count)

    @staticmethod
    def _build_style_summary(
        cluster_names: Dict[int, str],
        representatives: List[str],
    ) -> str:
        lines = ["Detected commit style patterns:"]
        for (cid, name), rep in zip(cluster_names.items(), representatives):
            lines.append(f"  [{name}]  e.g. \"{rep}\"")
        return "\n".join(lines)
