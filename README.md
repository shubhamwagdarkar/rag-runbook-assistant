# rag-runbook-assistant

A local RAG (Retrieval-Augmented Generation) chatbot that lets on-call engineers
ask plain-English questions and get cited answers directly from your internal
runbook library. No cloud indexing service required — everything runs locally using
FAISS and `sentence-transformers`.

## What It Does

1. **Indexes** your runbook markdown files into a local FAISS vector index using
   `sentence-transformers/all-MiniLM-L6-v2`
2. **Retrieves** the most semantically relevant runbook sections for any question
3. **Answers** via Claude with citations pointing back to the exact runbook and section

## Architecture

```
runbooks/*.md
      │
      ▼ ingester.py     — parse + split by H2/H3 heading
RunbookChunk[]
      │
      ▼ embedder.py     — sentence-transformers + FAISS IndexFlatIP
.index/ (FAISS + pickle)
      │
      ▼ embedder.search()
SearchResult[] (top-k chunks + cosine scores)
      │
      ▼ assistant.py    — Claude API with cited context prompt
AssistantResponse (answer + source list)
```

## Installation

```bash
pip install -r requirements.txt
```

> **Note:** `faiss-cpu` requires Python 3.8+ and a 64-bit OS.
> On Apple Silicon, use `conda install faiss-cpu` if pip installation fails.

Copy the example environment file and add your API key:

```bash
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY
```

## Usage

### Step 1 — Build the index

```bash
python main.py index
```

This reads all `*.md` files from `runbooks/`, embeds them, and writes the FAISS
index to `.index/`.

```bash
# Custom runbooks directory and index location
python main.py index --runbooks-dir /path/to/runbooks --index-dir /path/to/index
```

### Step 2 — Ask a question

```bash
python main.py ask "How do I fix database connection pool exhaustion?"
```

```bash
python main.py ask "What should I do when CPU is above 85%?" --top-k 6
```

```bash
# Suppress retrieved excerpt headers (just show the answer)
python main.py ask "How do I safely restart a service?" --no-sources
```

### All options

```
python main.py --help
python main.py index --help
python main.py ask --help
```

## Running Tests

```bash
pytest tests/ -v
```

No API key or network access is required for the test suite — sentence-transformers
and Anthropic are fully mocked.

## Configuration

Edit `config/settings.yaml` to change defaults:

| Key | Default | Description |
|-----|---------|-------------|
| `model_id` | `claude-sonnet-4-20250514` | Claude model for answering |
| `embedding_model` | `all-MiniLM-L6-v2` | Sentence-transformers model |
| `top_k` | `4` | Number of chunks retrieved per query |
| `index_dir` | `.index` | Where the FAISS index is saved |
| `runbooks_dir` | `runbooks` | Where markdown runbooks are loaded from |

Override the model at runtime:

```bash
LLM_MODEL_ID=claude-opus-4-20250514 python main.py ask "My question"
```

## Adding Your Own Runbooks

Drop any markdown file into `runbooks/` (or your custom directory) and re-run
`python main.py index`. The assistant uses H2 and H3 headings as natural chunk
boundaries, so well-structured markdown with descriptive headings produces the
best retrieval quality.

**Recommended structure per runbook:**

```markdown
# Runbook Title

## Symptoms
...

## Diagnosis
...

## Resolution
...

## Escalation
...
```

## What I Learned

- FAISS `IndexFlatIP` with L2-normalized embeddings is equivalent to cosine
  similarity — the right choice for semantic search over heterogeneous text
- `sentence-transformers/all-MiniLM-L6-v2` offers a strong quality-to-speed
  tradeoff: 22M parameters, 384-dim embeddings, sub-second indexing for hundreds
  of documents
- Splitting runbooks on H2/H3 headings (rather than fixed token windows) preserves
  semantic coherence — a "Resolution" section stays whole rather than being split
  mid-procedure
- Injecting cited context (title + section + file) into the Claude prompt lets the
  model attribute answers with no post-processing — the LLM learns citation format
  from the structured context block
- Mocking `SentenceTransformer` with a deterministic `numpy` encoder allows full
  unit testing of the FAISS pipeline without downloading any model weights

## License

MIT
