import pytest
from pydantic import ValidationError

from src.models import AssistantResponse, RunbookChunk, SearchResult


def _make_chunk(**overrides) -> RunbookChunk:
    defaults = dict(
        chunk_id="doc:0",
        source_file="runbook.md",
        title="My Runbook",
        section="Overview",
        text="Some content here.",
    )
    defaults.update(overrides)
    return RunbookChunk(**defaults)


class TestRunbookChunk:
    def test_all_fields_set(self):
        chunk = _make_chunk()
        assert chunk.chunk_id == "doc:0"
        assert chunk.source_file == "runbook.md"
        assert chunk.title == "My Runbook"
        assert chunk.section == "Overview"
        assert chunk.text == "Some content here."

    def test_missing_chunk_id_raises(self):
        with pytest.raises(ValidationError):
            RunbookChunk(source_file="f.md", title="T", section="S", text="txt")

    def test_missing_text_raises(self):
        with pytest.raises(ValidationError):
            RunbookChunk(chunk_id="x", source_file="f.md", title="T", section="S")

    def test_empty_text_allowed(self):
        chunk = _make_chunk(text="")
        assert chunk.text == ""

    def test_chunk_id_format(self):
        chunk = _make_chunk(chunk_id="database-connection-issues:3")
        assert ":" in chunk.chunk_id

    def test_source_file_stores_filename(self):
        chunk = _make_chunk(source_file="high-cpu-alert.md")
        assert chunk.source_file.endswith(".md")


class TestSearchResult:
    def test_stores_chunk_and_score(self):
        chunk = _make_chunk()
        result = SearchResult(chunk=chunk, score=0.87)
        assert result.chunk.chunk_id == "doc:0"
        assert result.score == 0.87

    def test_zero_score_allowed(self):
        result = SearchResult(chunk=_make_chunk(), score=0.0)
        assert result.score == 0.0

    def test_negative_score_allowed(self):
        # FAISS inner product can return negative values for poorly matched queries
        result = SearchResult(chunk=_make_chunk(), score=-0.12)
        assert result.score < 0

    def test_missing_chunk_raises(self):
        with pytest.raises(ValidationError):
            SearchResult(score=0.5)

    def test_chunk_accessible_via_result(self):
        chunk = _make_chunk(title="DB Runbook", section="Diagnosis")
        result = SearchResult(chunk=chunk, score=0.75)
        assert result.chunk.title == "DB Runbook"
        assert result.chunk.section == "Diagnosis"


class TestAssistantResponse:
    def test_sources_default_to_empty_list(self):
        resp = AssistantResponse(answer="Here is the answer.")
        assert resp.sources == []

    def test_answer_stored_correctly(self):
        resp = AssistantResponse(answer="Restart the service using kubectl rollout restart.")
        assert "kubectl" in resp.answer

    def test_sources_stored(self):
        resp = AssistantResponse(answer="Answer", sources=["Runbook A — Section 1", "Runbook B — Overview"])
        assert len(resp.sources) == 2
        assert "Runbook A — Section 1" in resp.sources

    def test_missing_answer_raises(self):
        with pytest.raises(ValidationError):
            AssistantResponse()

    def test_sources_list_is_independent(self):
        sources = ["Source A"]
        resp = AssistantResponse(answer="ok", sources=sources)
        sources.append("Source B")
        assert len(resp.sources) == 1
