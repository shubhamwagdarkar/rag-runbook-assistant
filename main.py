import os
from pathlib import Path

import typer
import yaml
from dotenv import load_dotenv
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

import anthropic

from src.assistant import ask as rag_ask
from src.embedder import RunbookIndex
from src.ingester import load_runbooks

load_dotenv()

# Load defaults from config
_settings_path = Path(__file__).parent / "config" / "settings.yaml"
with open(_settings_path) as _f:
    _settings = yaml.safe_load(_f)

_DEFAULT_MODEL = os.getenv("LLM_MODEL_ID", _settings.get("model_id", "claude-sonnet-4-20250514"))
_DEFAULT_TOP_K = int(_settings.get("top_k", 4))
_DEFAULT_INDEX_DIR = Path(_settings.get("index_dir", ".index"))
_DEFAULT_RUNBOOKS_DIR = Path(_settings.get("runbooks_dir", "runbooks"))

app = typer.Typer(help="RAG assistant that answers questions from your internal runbooks.", add_completion=False)
console = Console()


@app.command()
def index(
    runbooks_dir: Path = typer.Option(_DEFAULT_RUNBOOKS_DIR, "--runbooks-dir", "-r", help="Directory containing runbook markdown files."),
    index_dir: Path = typer.Option(_DEFAULT_INDEX_DIR, "--index-dir", "-i", help="Directory where the FAISS index will be saved."),
) -> None:
    """Build the semantic search index from runbook markdown files."""
    if not runbooks_dir.exists():
        console.print(f"[red]Runbooks directory not found: {runbooks_dir}[/red]")
        raise typer.Exit(1)

    console.print(f"Loading runbooks from [bold]{runbooks_dir}[/bold] ...")
    chunks = load_runbooks(runbooks_dir)
    if not chunks:
        console.print(f"[red]No markdown files found in {runbooks_dir}[/red]")
        raise typer.Exit(1)

    console.print(f"Embedding [bold]{len(chunks)}[/bold] chunks (this may take a moment) ...")
    idx = RunbookIndex(model_name=_settings.get("embedding_model", "all-MiniLM-L6-v2"))
    idx.build(chunks)
    idx.save(index_dir)

    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_row("[green]Index saved[/green]", str(index_dir))
    table.add_row("[green]Chunks indexed[/green]", str(len(chunks)))
    console.print(table)


@app.command(name="ask")
def ask_cmd(
    query: str = typer.Argument(..., help="Question to ask the runbook assistant."),
    top_k: int = typer.Option(_DEFAULT_TOP_K, "--top-k", "-k", help="Number of runbook excerpts to retrieve."),
    index_dir: Path = typer.Option(_DEFAULT_INDEX_DIR, "--index-dir", "-i", help="Directory containing the FAISS index."),
    model: str = typer.Option(_DEFAULT_MODEL, "--model", "-m", help="LLM model ID to use."),
    show_sources: bool = typer.Option(True, "--show-sources/--no-sources", help="Print retrieved source excerpts."),
) -> None:
    """Ask a question and get a cited answer from runbook content."""
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        console.print("[red]ANTHROPIC_API_KEY is not set. Add it to .env or your environment.[/red]")
        raise typer.Exit(1)

    index_file = index_dir / "runbook_index.faiss"
    if not index_file.exists():
        console.print(f"[red]No index found at {index_dir}. Run 'python main.py index' first.[/red]")
        raise typer.Exit(1)

    idx = RunbookIndex(model_name=_settings.get("embedding_model", "all-MiniLM-L6-v2"))
    idx.load(index_dir)
    results = idx.search(query, top_k=top_k)

    if show_sources and results:
        console.print("\n[bold dim]Retrieved excerpts:[/bold dim]")
        for i, r in enumerate(results, 1):
            console.print(
                f"  [{i}] {r.chunk.title} — [italic]{r.chunk.section}[/italic]  "
                f"[dim](score: {r.score:.3f})[/dim]"
            )
        console.print()

    client = anthropic.Anthropic(api_key=api_key)
    response = rag_ask(query, results, client, model)

    console.print(Panel(Markdown(response.answer), title="[bold green]Answer[/bold green]", border_style="green"))

    if response.sources:
        console.print("\n[bold]Sources:[/bold]")
        for source in response.sources:
            console.print(f"  [cyan]-[/cyan] {source}")


if __name__ == "__main__":
    app()
