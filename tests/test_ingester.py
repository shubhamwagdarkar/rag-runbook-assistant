import textwrap
from pathlib import Path

import pytest

from src.ingester import _chunk_file, _extract_title, _split_by_heading, load_runbooks

SAMPLE_RUNBOOK = textwrap.dedent("""\
    # Database Connection Issues

    Intro paragraph before any sections.

    ## Symptoms

    High connection count, timeout errors.

    ## Diagnosis

    Run `SELECT count(*) FROM pg_stat_activity;`

    ### Sub-step

    Check idle connections by state.

    ## Resolution

    Restart the connection pooler.
""")

MINIMAL_RUNBOOK = textwrap.dedent("""\
    No heading here. Just some body text.
    More text on the next line.
""")


class TestExtractTitle:
    def test_extracts_h1_heading(self):
        assert _extract_title(SAMPLE_RUNBOOK, "fallback") == "Database Connection Issues"

    def test_falls_back_to_stem_when_no_h1(self):
        result = _extract_title(MINIMAL_RUNBOOK, "my-runbook-file")
        assert result == "My Runbook File"

    def test_replaces_hyphens_with_spaces(self):
        result = _extract_title("no h1", "high-cpu-alert")
        assert result == "High Cpu Alert"

    def test_strips_whitespace_from_title(self):
        content = "#   Spaced Title   \n\nBody."
        assert _extract_title(content, "fallback") == "Spaced Title"

    def test_returns_first_h1_only(self):
        content = "# First\n\nBody.\n\n# Second\n"
        assert _extract_title(content, "fb") == "First"


class TestSplitByHeading:
    def test_section_count_matches_h2_h3(self):
        sections = _split_by_heading(SAMPLE_RUNBOOK)
        # H2: Symptoms, Diagnosis, Resolution; H3: Sub-step => 4 sections
        assert len(sections) == 4

    def test_section_headings_extracted(self):
        sections = _split_by_heading(SAMPLE_RUNBOOK)
        headings = [h for h, _ in sections]
        assert "Symptoms" in headings
        assert "Diagnosis" in headings
        assert "Resolution" in headings
        assert "Sub-step" in headings

    def test_section_body_contains_content(self):
        sections = _split_by_heading(SAMPLE_RUNBOOK)
        bodies = {h: b for h, b in sections}
        assert "timeout errors" in bodies["Symptoms"]
        assert "pg_stat_activity" in bodies["Diagnosis"]

    def test_no_headings_returns_general_section(self):
        sections = _split_by_heading(MINIMAL_RUNBOOK)
        assert len(sections) == 1
        assert sections[0][0] == "General"
        assert "body text" in sections[0][1]

    def test_empty_content_returns_general_section(self):
        sections = _split_by_heading("")
        assert sections == [("General", "")]

    def test_h1_not_treated_as_section(self):
        content = "# Title\n\n## Section A\n\nContent A.\n"
        sections = _split_by_heading(content)
        headings = [h for h, _ in sections]
        assert "Title" not in headings
        assert "Section A" in headings


class TestChunkFile:
    def test_chunks_created_for_each_section(self, tmp_path):
        md = tmp_path / "test-runbook.md"
        md.write_text(SAMPLE_RUNBOOK, encoding="utf-8")
        chunks = _chunk_file(md)
        assert len(chunks) == 4

    def test_chunk_source_file_is_filename_only(self, tmp_path):
        md = tmp_path / "my-runbook.md"
        md.write_text(SAMPLE_RUNBOOK, encoding="utf-8")
        for chunk in _chunk_file(md):
            assert chunk.source_file == "my-runbook.md"

    def test_chunk_title_from_h1(self, tmp_path):
        md = tmp_path / "runbook.md"
        md.write_text(SAMPLE_RUNBOOK, encoding="utf-8")
        for chunk in _chunk_file(md):
            assert chunk.title == "Database Connection Issues"

    def test_chunk_id_contains_stem_and_index(self, tmp_path):
        md = tmp_path / "db-issues.md"
        md.write_text(SAMPLE_RUNBOOK, encoding="utf-8")
        chunks = _chunk_file(md)
        for chunk in chunks:
            assert chunk.chunk_id.startswith("db-issues:")

    def test_empty_sections_filtered_out(self, tmp_path):
        content = "# Title\n\n## Empty Section\n\n## Non-empty\n\nActual content here.\n"
        md = tmp_path / "runbook.md"
        md.write_text(content, encoding="utf-8")
        chunks = _chunk_file(md)
        # "Empty Section" has no body text so it should be filtered
        assert all(c.text for c in chunks)

    def test_chunk_text_is_stripped(self, tmp_path):
        content = "# T\n\n## S\n\n   content with leading whitespace   \n"
        md = tmp_path / "r.md"
        md.write_text(content, encoding="utf-8")
        chunks = _chunk_file(md)
        for chunk in chunks:
            assert chunk.text == chunk.text.strip()


class TestLoadRunbooks:
    def test_loads_all_markdown_files(self, tmp_path):
        (tmp_path / "runbook1.md").write_text(SAMPLE_RUNBOOK, encoding="utf-8")
        (tmp_path / "runbook2.md").write_text(SAMPLE_RUNBOOK.replace("Database", "Network"), encoding="utf-8")
        chunks = load_runbooks(tmp_path)
        sources = {c.source_file for c in chunks}
        assert "runbook1.md" in sources
        assert "runbook2.md" in sources

    def test_returns_empty_list_for_empty_dir(self, tmp_path):
        assert load_runbooks(tmp_path) == []

    def test_ignores_non_markdown_files(self, tmp_path):
        (tmp_path / "notes.txt").write_text("some text")
        (tmp_path / "config.yaml").write_text("key: value")
        (tmp_path / "runbook.md").write_text(SAMPLE_RUNBOOK, encoding="utf-8")
        chunks = load_runbooks(tmp_path)
        assert all(c.source_file.endswith(".md") for c in chunks)

    def test_total_chunk_count(self, tmp_path):
        (tmp_path / "a.md").write_text(SAMPLE_RUNBOOK, encoding="utf-8")
        (tmp_path / "b.md").write_text(SAMPLE_RUNBOOK, encoding="utf-8")
        chunks = load_runbooks(tmp_path)
        # 4 sections each => 8 total
        assert len(chunks) == 8

    def test_chunks_ordered_by_filename(self, tmp_path):
        (tmp_path / "zzz.md").write_text("# Z\n\n## S\n\nz content\n", encoding="utf-8")
        (tmp_path / "aaa.md").write_text("# A\n\n## S\n\na content\n", encoding="utf-8")
        chunks = load_runbooks(tmp_path)
        assert chunks[0].source_file == "aaa.md"
        assert chunks[-1].source_file == "zzz.md"
