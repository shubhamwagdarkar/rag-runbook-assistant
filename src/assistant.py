import anthropic

from .models import AssistantResponse, SearchResult

_SYSTEM_PROMPT = (
    "You are a knowledgeable on-call assistant. Answer questions using ONLY the "
    "runbook excerpts provided below. If the answer cannot be found in the excerpts, "
    "say so clearly — do not speculate. Always cite which runbook title and section "
    "your answer comes from."
)


def build_context(results: list[SearchResult]) -> str:
    """Format retrieved chunks into a numbered context block for the prompt."""
    if not results:
        return ""
    parts = []
    for i, r in enumerate(results, 1):
        header = f"[{i}] {r.chunk.title} — {r.chunk.section} (file: {r.chunk.source_file})"
        parts.append(f"{header}\n{r.chunk.text}")
    return "\n\n---\n\n".join(parts)


def ask(
    query: str,
    results: list[SearchResult],
    client: anthropic.Anthropic,
    model: str,
    max_tokens: int = 1024,
) -> AssistantResponse:
    """Call the LLM with retrieved context and return a cited answer."""
    if not results:
        return AssistantResponse(answer="No relevant runbook content found for that query.", sources=[])

    context = build_context(results)
    user_message = f"Runbook excerpts:\n\n{context}\n\nQuestion: {query}"

    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    answer_text = response.content[0].text
    # Deduplicate sources, preserving insertion order
    seen: set[str] = set()
    sources: list[str] = []
    for r in results:
        label = f"{r.chunk.title} — {r.chunk.section}"
        if label not in seen:
            seen.add(label)
            sources.append(label)

    return AssistantResponse(answer=answer_text, sources=sources)
