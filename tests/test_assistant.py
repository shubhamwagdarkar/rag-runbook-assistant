from unittest.mock import MagicMock

import pytest

from src.assistant import _SYSTEM_PROMPT, ask, build_context
from src.models import AssistantResponse, RunbookChunk, SearchResult


def _make_result(i: int, score: float = 0.9) -> SearchResult:
    chunk = RunbookChunk(
        chunk_id=f"doc:{i}",
        source_file=f"runbook{i}.md",
        title=f"Runbook {i}",
        section=f"Section {i}",
        text=f"Detailed content for section {i}. Fix the problem by doing step {i}.",
    )
    return SearchResult(chunk=chunk, score=score)


def _make_client(answer_text: str = "Here is the answer.") -> MagicMock:
    client = MagicMock()
    client.messages.create.return_value.content = [MagicMock(text=answer_text)]
    return client


class TestBuildContext:
    def test_empty_results_returns_empty_string(self):
        assert build_context([]) == ""

    def test_single_result_contains_title(self):
        ctx = build_context([_make_result(0)])
        assert "Runbook 0" in ctx

    def test_single_result_contains_section(self):
        ctx = build_context([_make_result(0)])
        assert "Section 0" in ctx

    def test_single_result_contains_text(self):
        ctx = build_context([_make_result(0)])
        assert "Detailed content for section 0" in ctx

    def test_single_result_contains_source_file(self):
        ctx = build_context([_make_result(0)])
        assert "runbook0.md" in ctx

    def test_multiple_results_numbered_from_one(self):
        ctx = build_context([_make_result(0), _make_result(1)])
        assert "[1]" in ctx
        assert "[2]" in ctx

    def test_multiple_results_separated_by_divider(self):
        ctx = build_context([_make_result(0), _make_result(1)])
        assert "---" in ctx

    def test_all_results_appear_in_context(self):
        results = [_make_result(i) for i in range(3)]
        ctx = build_context(results)
        for i in range(3):
            assert f"Runbook {i}" in ctx

    def test_context_preserves_chunk_text_content(self):
        result = _make_result(7)
        ctx = build_context([result])
        assert "step 7" in ctx


class TestAsk:
    def test_ask_returns_assistant_response(self):
        client = _make_client("Restart the service.")
        response = ask("How do I restart?", [_make_result(0)], client, "test-model")
        assert isinstance(response, AssistantResponse)

    def test_ask_answer_from_llm(self):
        client = _make_client("Run kubectl rollout restart.")
        response = ask("restart?", [_make_result(0)], client, "test-model")
        assert "kubectl rollout restart" in response.answer

    def test_ask_calls_api_with_correct_model(self):
        client = _make_client()
        ask("query", [_make_result(0)], client, "claude-model-xyz")
        call_kwargs = client.messages.create.call_args.kwargs
        assert call_kwargs["model"] == "claude-model-xyz"

    def test_ask_passes_system_prompt(self):
        client = _make_client()
        ask("query", [_make_result(0)], client, "test-model")
        call_kwargs = client.messages.create.call_args.kwargs
        assert call_kwargs["system"] == _SYSTEM_PROMPT

    def test_ask_includes_query_in_user_message(self):
        client = _make_client()
        ask("how do I fix the database?", [_make_result(0)], client, "test-model")
        call_kwargs = client.messages.create.call_args.kwargs
        user_content = call_kwargs["messages"][0]["content"]
        assert "how do I fix the database?" in user_content

    def test_ask_includes_context_in_user_message(self):
        client = _make_client()
        ask("query", [_make_result(0)], client, "test-model")
        call_kwargs = client.messages.create.call_args.kwargs
        user_content = call_kwargs["messages"][0]["content"]
        assert "Runbook 0" in user_content

    def test_ask_returns_sources(self):
        client = _make_client()
        response = ask("query", [_make_result(0)], client, "test-model")
        assert len(response.sources) >= 1
        assert "Runbook 0" in response.sources[0]

    def test_ask_deduplicates_sources(self):
        # Same title+section on two results => one source entry
        r1 = _make_result(0)
        r2 = SearchResult(chunk=r1.chunk, score=0.7)
        client = _make_client()
        response = ask("query", [r1, r2], client, "test-model")
        assert response.sources.count("Runbook 0 — Section 0") == 1

    def test_ask_multiple_sources(self):
        client = _make_client()
        results = [_make_result(i) for i in range(3)]
        response = ask("query", results, client, "test-model")
        assert len(response.sources) == 3

    def test_ask_empty_results_returns_no_content_message(self):
        client = _make_client()
        response = ask("query", [], client, "test-model")
        assert "No relevant" in response.answer

    def test_ask_empty_results_does_not_call_api(self):
        client = _make_client()
        ask("query", [], client, "test-model")
        client.messages.create.assert_not_called()

    def test_ask_empty_results_sources_empty(self):
        client = _make_client()
        response = ask("query", [], client, "test-model")
        assert response.sources == []

    def test_ask_passes_max_tokens(self):
        client = _make_client()
        ask("query", [_make_result(0)], client, "test-model", max_tokens=512)
        call_kwargs = client.messages.create.call_args.kwargs
        assert call_kwargs["max_tokens"] == 512
