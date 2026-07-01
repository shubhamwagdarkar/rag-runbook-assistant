import re
from pathlib import Path

from .models import RunbookChunk


def load_runbooks(runbooks_dir: Path) -> list[RunbookChunk]:
    """Load and chunk all markdown runbooks from a directory."""
    chunks: list[RunbookChunk] = []
    for md_file in sorted(runbooks_dir.glob("*.md")):
        chunks.extend(_chunk_file(md_file))
    return chunks


def _chunk_file(path: Path) -> list[RunbookChunk]:
    """Split a single runbook markdown file into section chunks."""
    content = path.read_text(encoding="utf-8")
    title = _extract_title(content, path.stem)
    sections = _split_by_heading(content)
    chunks = []
    for i, (heading, text) in enumerate(sections):
        stripped = text.strip()
        if not stripped:
            continue
        chunks.append(
            RunbookChunk(
                chunk_id=f"{path.stem}:{i}",
                source_file=path.name,
                title=title,
                section=heading,
                text=stripped,
            )
        )
    return chunks


def _extract_title(content: str, fallback: str) -> str:
    """Extract the H1 title from the document, or derive one from the filename."""
    match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
    if match:
        return match.group(1).strip()
    return fallback.replace("-", " ").title()


def _split_by_heading(content: str) -> list[tuple[str, str]]:
    """Split content on H2/H3 headings, returning (heading, body) pairs."""
    pattern = re.compile(r"^(#{2,3})\s+(.+)$", re.MULTILINE)
    matches = list(pattern.finditer(content))
    if not matches:
        return [("General", content)]
    sections = []
    for i, match in enumerate(matches):
        heading = match.group(2).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        sections.append((heading, content[start:end]))
    return sections
