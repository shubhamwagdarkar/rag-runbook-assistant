from pydantic import BaseModel, Field


class RunbookChunk(BaseModel):
    """A single section extracted from a runbook document."""

    chunk_id: str
    source_file: str
    title: str
    section: str
    text: str


class SearchResult(BaseModel):
    """A retrieved chunk with its cosine similarity score."""

    chunk: RunbookChunk
    score: float


class AssistantResponse(BaseModel):
    """The final answer from the RAG assistant with source citations."""

    answer: str
    sources: list[str] = Field(default_factory=list)
