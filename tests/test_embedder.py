from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from src.embedder import RunbookIndex, _CHUNKS_FILE, _INDEX_FILE
from src.models import RunbookChunk, SearchResult


def _make_chunk(i: int) -> RunbookChunk:
    return RunbookChunk(
        chunk_id=f"doc:{i}",
        source_file="runbook.md",
        title="Test Runbook",
        section=f"Section {i}",
        text=f"Content for section number {i}.",
    )


def _mock_encode(n_dims: int = 16):
    """Return a mock encode function that produces deterministic unit vectors."""
    rng = np.random.default_rng(42)

    def encode(texts, normalize_embeddings=True, show_progress_bar=False):
        n = len(texts)
        vecs = rng.random((n, n_dims)).astype(np.float32)
        if normalize_embeddings:
            norms = np.linalg.norm(vecs, axis=1, keepdims=True)
            vecs = vecs / np.where(norms == 0, 1.0, norms)
        return vecs

    return encode


@pytest.fixture
def patched_index():
    """Return a RunbookIndex with SentenceTransformer mocked out."""
    with patch("src.embedder.SentenceTransformer") as MockST:
        MockST.return_value.encode = _mock_encode()
        yield RunbookIndex()


class TestBuild:
    def test_build_sets_chunk_count(self, patched_index):
        chunks = [_make_chunk(i) for i in range(5)]
        patched_index.build(chunks)
        assert len(patched_index._chunks) == 5

    def test_build_creates_faiss_index(self, patched_index):
        chunks = [_make_chunk(i) for i in range(3)]
        patched_index.build(chunks)
        assert patched_index._index is not None

    def test_build_index_contains_all_vectors(self, patched_index):
        chunks = [_make_chunk(i) for i in range(6)]
        patched_index.build(chunks)
        assert patched_index._index.ntotal == 6

    def test_build_with_single_chunk(self, patched_index):
        patched_index.build([_make_chunk(0)])
        assert patched_index._index.ntotal == 1

    def test_build_empty_raises(self, patched_index):
        with pytest.raises(ValueError, match="empty"):
            patched_index.build([])

    def test_build_stores_original_chunks(self, patched_index):
        chunks = [_make_chunk(i) for i in range(3)]
        patched_index.build(chunks)
        for original, stored in zip(chunks, patched_index._chunks):
            assert original.chunk_id == stored.chunk_id


class TestSaveLoad:
    def test_save_creates_index_file(self, patched_index, tmp_path):
        patched_index.build([_make_chunk(i) for i in range(3)])
        patched_index.save(tmp_path)
        assert (tmp_path / _INDEX_FILE).exists()

    def test_save_creates_chunks_file(self, patched_index, tmp_path):
        patched_index.build([_make_chunk(i) for i in range(3)])
        patched_index.save(tmp_path)
        assert (tmp_path / _CHUNKS_FILE).exists()

    def test_save_raises_if_not_built(self, patched_index, tmp_path):
        with pytest.raises(RuntimeError, match="not been built"):
            patched_index.save(tmp_path)

    def test_load_restores_chunk_count(self, tmp_path):
        with patch("src.embedder.SentenceTransformer") as MockST:
            MockST.return_value.encode = _mock_encode()
            idx = RunbookIndex()
            idx.build([_make_chunk(i) for i in range(4)])
            idx.save(tmp_path)

            idx2 = RunbookIndex()
            idx2.load(tmp_path)
            assert len(idx2._chunks) == 4

    def test_load_restores_index_ntotal(self, tmp_path):
        with patch("src.embedder.SentenceTransformer") as MockST:
            MockST.return_value.encode = _mock_encode()
            idx = RunbookIndex()
            idx.build([_make_chunk(i) for i in range(4)])
            idx.save(tmp_path)

            idx2 = RunbookIndex()
            idx2.load(tmp_path)
            assert idx2._index.ntotal == 4

    def test_load_preserves_chunk_metadata(self, tmp_path):
        with patch("src.embedder.SentenceTransformer") as MockST:
            MockST.return_value.encode = _mock_encode()
            idx = RunbookIndex()
            chunks = [_make_chunk(i) for i in range(3)]
            idx.build(chunks)
            idx.save(tmp_path)

            idx2 = RunbookIndex()
            idx2.load(tmp_path)
            loaded_ids = [c.chunk_id for c in idx2._chunks]
            assert loaded_ids == [c.chunk_id for c in chunks]

    def test_load_raises_if_files_missing(self, tmp_path):
        with patch("src.embedder.SentenceTransformer"):
            idx = RunbookIndex()
            with pytest.raises(FileNotFoundError):
                idx.load(tmp_path)


class TestSearch:
    def test_search_returns_list_of_search_results(self, patched_index):
        patched_index.build([_make_chunk(i) for i in range(5)])
        results = patched_index.search("test query")
        assert all(isinstance(r, SearchResult) for r in results)

    def test_search_respects_top_k(self, patched_index):
        patched_index.build([_make_chunk(i) for i in range(10)])
        results = patched_index.search("query", top_k=3)
        assert len(results) == 3

    def test_search_top_k_capped_at_chunk_count(self, patched_index):
        patched_index.build([_make_chunk(i) for i in range(2)])
        results = patched_index.search("query", top_k=10)
        assert len(results) == 2

    def test_search_results_have_float_scores(self, patched_index):
        patched_index.build([_make_chunk(i) for i in range(4)])
        results = patched_index.search("anything")
        assert all(isinstance(r.score, float) for r in results)

    def test_search_empty_index_returns_empty_list(self, patched_index):
        results = patched_index.search("query")
        assert results == []

    def test_search_default_top_k_is_4(self, patched_index):
        patched_index.build([_make_chunk(i) for i in range(8)])
        results = patched_index.search("query")
        assert len(results) == 4

    def test_search_result_chunks_match_built_chunks(self, patched_index):
        chunks = [_make_chunk(i) for i in range(5)]
        patched_index.build(chunks)
        results = patched_index.search("content", top_k=5)
        returned_ids = {r.chunk.chunk_id for r in results}
        original_ids = {c.chunk_id for c in chunks}
        assert returned_ids.issubset(original_ids)
