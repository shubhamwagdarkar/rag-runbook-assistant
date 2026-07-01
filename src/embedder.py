import pickle
from pathlib import Path
from typing import Optional

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from .models import RunbookChunk, SearchResult

_INDEX_FILE = "runbook_index.faiss"
_CHUNKS_FILE = "runbook_chunks.pkl"


class RunbookIndex:
    """FAISS-backed semantic index over runbook chunks."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model: SentenceTransformer = SentenceTransformer(model_name)
        self._index: Optional[faiss.IndexFlatIP] = None
        self._chunks: list[RunbookChunk] = []

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def build(self, chunks: list[RunbookChunk]) -> None:
        """Encode chunks and populate the FAISS index."""
        if not chunks:
            raise ValueError("Cannot build an index from an empty chunk list.")
        self._chunks = chunks
        texts = [f"{c.title} — {c.section}\n{c.text}" for c in chunks]
        embeddings = self._encode(texts)
        dim = embeddings.shape[1]
        self._index = faiss.IndexFlatIP(dim)
        self._index.add(embeddings)

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save(self, directory: Path) -> None:
        """Save the FAISS index and chunk metadata to disk."""
        if self._index is None:
            raise RuntimeError("Index has not been built yet.")
        directory.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self._index, str(directory / _INDEX_FILE))
        with open(directory / _CHUNKS_FILE, "wb") as fh:
            pickle.dump(self._chunks, fh)

    def load(self, directory: Path) -> None:
        """Load a previously saved index and chunk metadata from disk."""
        index_path = directory / _INDEX_FILE
        chunks_path = directory / _CHUNKS_FILE
        if not index_path.exists() or not chunks_path.exists():
            raise FileNotFoundError(f"Index files not found in {directory}")
        self._index = faiss.read_index(str(index_path))
        with open(chunks_path, "rb") as fh:
            self._chunks = pickle.load(fh)

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(self, query: str, top_k: int = 4) -> list[SearchResult]:
        """Return the top-k most relevant chunks for the query."""
        if self._index is None or not self._chunks:
            return []
        k = min(top_k, len(self._chunks))
        q_vec = self._encode([query])
        scores, indices = self._index.search(q_vec, k)
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0:
                continue
            results.append(SearchResult(chunk=self._chunks[int(idx)], score=float(score)))
        return results

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _encode(self, texts: list[str]) -> np.ndarray:
        vecs = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return vecs.astype(np.float32)
