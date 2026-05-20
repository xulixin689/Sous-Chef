# Anytime AI Sous-Chef

Locally runnable FastAPI + WebSocket prototype for the Anytime AI sous-chef interview project. The current build includes a chat skeleton, persisted memory MVP, and transparent local lexical RAG debugging over recipe and technique corpora.

The current retrieval MVP uses plain lexical TF-IDF over chunk text. Likely future upgrades are hybrid retrieval, reranking, query rewrite/decomposition, and structured metadata extraction during corpus ingestion.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python run.py
```

Open `http://localhost:8000`.

For local demo reset:

```bash
python scripts/reset_dev_memory.py
```

## Test

```bash
pytest
```
