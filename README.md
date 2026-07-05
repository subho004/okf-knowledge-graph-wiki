# 🧠 Company Knowledge Builder

> Turn a pile of company files into a structured, linked, AI-queryable knowledge base — in one `python main.py`.

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/python-3.14-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white">
  <img alt="Gemini" src="https://img.shields.io/badge/LLM-Gemini%203-4285F4?logo=google&logoColor=white">
  <img alt="SQLite" src="https://img.shields.io/badge/store-SQLite%20%2B%20sqlite--vec-003B57?logo=sqlite&logoColor=white">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="Status" src="https://img.shields.io/badge/status-POC-orange">
</p>

Company Knowledge Builder ingests heterogeneous artifacts (ZIP, PDF, DOCX, Swagger/OpenAPI, SQL DDL, Markdown, …), analyzes their structure, builds a dependency graph, and uses **Google Gemini** to generate a linked **Open Knowledge Format (OKF)** bundle of Markdown pages you can browse, search, and chat with.

It's a **proof of concept**: everything runs on-device with **zero external services** — no Postgres, no Redis, no cloud (Docker optional). Just SQLite (+ `sqlite-vec`), the local filesystem, and a Gemini API key.

---

## 📸 Screenshots

> Generated from the [Weaveworks **Sock Shop**](https://github.com/microservices-demo/microservices-demo) cloud-native reference app — sample inputs included under [`examples/sock-shop/`](examples/sock-shop).

|  |  |
|--|--|
| **Dependency graph** — typed nodes, colour-coded relationships | **Knowledge explorer** — OKF page with resolved wiki-links |
| [![Dependency graph](assets/03-graph.png)](assets/03-graph.png) | [![Knowledge explorer](assets/02-explorer.png)](assets/02-explorer.png) |
| **RAG chat** — grounded, streamed answer with citations | **Documentation health** — coverage, links, freshness |
| [![RAG chat](assets/04-chat.png)](assets/04-chat.png) | [![Documentation health](assets/05-health.png)](assets/05-health.png) |

<p align="center"><a href="assets/01-projects.png"><img src="assets/01-projects.png" alt="Projects" width="70%"></a></p>

---

## ✨ Features

- **📥 Universal ingestion** — ZIP, PDF, DOCX, PPTX, XLSX, HTML, Swagger/OpenAPI (JSON & YAML), SQL DDL, and Markdown, via a pluggable adapter system.
- **🔎 Deterministic structure analysis** — detects languages, frameworks, services, APIs, databases, and queues with heuristics (no LLM, no hallucinations).
- **🕸️ Dependency graph** — a NetworkX `DiGraph` of typed entities and relationships (`READS_FROM`, `PUBLISHES_TO`, `EXPOSES`, `USES`, `CALLS`), persisted as `graph.json`.
- **📝 OKF page generation** — Gemini extracts concepts into structured pages with YAML frontmatter, wiki-links, Mermaid diagrams, and freshness scores.
- **🔗 Auto wiki-linking** — cross-references are resolved into relative Markdown links; dangling references become stub pages.
- **⚡ Hybrid search** — BM25 keyword + `sqlite-vec` semantic KNN, fused with Reciprocal Rank Fusion.
- **💬 RAG chat** — retrieval + graph-neighborhood context → Gemini answer **streamed over SSE** with page citations.
- **📊 AI insights** — change-impact analysis, onboarding learning paths, and a documentation-health report.
- **📡 Live progress** — the 7-stage pipeline streams progress to the browser over Server-Sent Events.

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                    Client (HTTP / SSE)                       │
└───────────────────────────────┬──────────────────────────────┘
                                │
┌───────────────────────────────▼──────────────────────────────┐
│                 FastAPI (uvicorn, single process)            │
│                                                              │
│  routes ──▶ services ──▶ repositories ──▶ SQLite (aiosqlite) │
│                    │                                          │
│                    ├──▶ Gemini (google-genai)                │
│                    └──▶ BackgroundTasks ──▶ 7-stage pipeline  │
└───────────────────────────────┬──────────────────────────────┘
                                │ reads / writes
┌───────────────────────────────▼──────────────────────────────┐
│  data/                                                        │
│  ├── okf.db            SQLite + sqlite-vec (pages + vectors)  │
│  ├── uploads/          raw uploaded files                    │
│  └── projects/{id}/                                          │
│      ├── graph.json    NetworkX node-link graph              │
│      └── knowledge/    generated OKF .md files               │
└──────────────────────────────────────────────────────────────┘
```

### The 7-stage pipeline

| # | Stage | What it does | LLM? |
|---|-------|--------------|:----:|
| 1 | **Source Adapter** | Normalize every file to Markdown `SourceDocument`s | — |
| 2 | **Structure Analyzer** | Heuristic project manifest (languages, services, DBs…) | — |
| 3 | **Dependency Graph** | Build & persist a typed NetworkX graph | — |
| 4 | **Concept Extractor** | Structured `ConceptPage` extraction per document | ✅ |
| 5 | **Knowledge Linker** | Resolve wiki-links, create stub pages | — |
| 6 | **OKF Generator** | Write `.md` files + `okf_pages` rows | — |
| 7 | **Embedder & Indexer** | Embed pages into `sqlite-vec`; BM25 built on demand | ✅ |

---

## 🧰 Tech stack

| Layer | Technology |
|-------|------------|
| Framework | FastAPI + Uvicorn (async, SSE) |
| Language | Python 3.14 (managed with [`uv`](https://docs.astral.sh/uv/)) |
| Database | SQLite via `aiosqlite` + SQLAlchemy 2.0 (async) |
| Vector search | [`sqlite-vec`](https://github.com/asg017/sqlite-vec) |
| Keyword search | `rank-bm25` |
| Graph | NetworkX (`graph.json`) |
| Parsing | [MarkItDown](https://github.com/microsoft/markitdown), PyYAML |
| LLM & embeddings | **Google Gemini** (`google-genai`) — `gemini-3.1-flash-lite`, `gemini-embedding-001` |
| Validation | Pydantic v2 + pydantic-settings |

---

## 🚀 Quickstart

### Prerequisites

- Python **3.14** and [`uv`](https://docs.astral.sh/uv/getting-started/installation/)
- A **Google Gemini API key** ([get one here](https://aistudio.google.com/apikey))

### 1. Install

```bash
uv venv --python 3.14.2
uv pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.sample .env
# then edit .env and set your key:
#   GEMINI_API_KEY=your-gemini-api-key
```

### 3. Run

```bash
uv run uvicorn main:app --reload
# → http://127.0.0.1:8000
```

- **Web UI:** [http://127.0.0.1:8000/app/](http://127.0.0.1:8000/app/)
- **Health check:** [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- **Interactive API docs:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

The SQLite database, `sqlite-vec` table, and `data/` directories are created automatically on first startup. The frontend is a dependency-free vanilla HTML/CSS/JS app served by FastAPI at `/app` — no build step.

### 4. Try it with sample data

Open the UI at [`/app`](http://127.0.0.1:8000/app/), click **New Project**, and drop in the files from [`examples/sock-shop/`](examples/sock-shop) (the Weaveworks Sock Shop reference app). Or from the CLI:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/projects \
  -F "name=Sock Shop" -F "description=Cloud-native reference microservices" \
  $(for f in examples/sock-shop/*; do echo -n " -F files=@$f"; done)
```

The screenshots above were produced from exactly this dataset.

### Run with Docker (optional)

```bash
cp .env.sample .env        # set GEMINI_API_KEY
docker compose up --build  # → http://localhost:8000/app/
```

The image is a slim, non-root Python 3.14 build (deps installed with `uv`); a named volume (`okf-data`) persists the SQLite DB and generated OKF bundles across runs.

---

## ⚙️ Configuration

All settings load from the environment or `.env` (see [`app/core/config.py`](app/core/config.py)).

| Variable | Default | Description |
|----------|---------|-------------|
| `GEMINI_API_KEY` | _(required)_ | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` | Generation model |
| `GEMINI_THINKING` | `low` | Thinking level: `low` \| `medium` \| `high` |
| `GEMINI_EMBED_MODEL` | `gemini-embedding-001` | Embedding model (1536-dim) |
| `DATA_DIR` | `./data` | Root for the SQLite DB, uploads, and generated bundles |
| `PORT` | `8000` | Server port |
| `DEBUG` | `False` | Enable debug logging + reload |

---

## 📡 API reference

Base path: `/api/v1`

### Ingestion & jobs

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/projects` | Upload files (multipart) → create project + start pipeline |
| `GET` | `/jobs/{job_id}/status` | Poll ingestion job status |
| `GET` | `/jobs/{job_id}/stream` | **SSE** live pipeline progress |

### Knowledge

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/projects` | List projects (paginated) |
| `GET` | `/projects/{id}/details` | Project details + health score |
| `GET` | `/projects/{id}/pages` | List OKF pages (paginated, `?type=`) |
| `GET` | `/projects/{id}/pages/{slug}` | Single OKF page (Markdown + metadata) |
| `GET` | `/projects/{id}/graph` | Dependency graph (node-link JSON) |

### Search & AI

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/projects/{id}/search?q=&mode=&k=` | Hybrid / `bm25` / `vec` search |
| `GET` | `/projects/{id}/chat/stream?q=` | **SSE** RAG chat with citations |
| `POST` | `/projects/{id}/impact/{slug}` | Change-impact analysis |
| `POST` | `/projects/{id}/onboarding` | Onboarding learning path |
| `GET` | `/projects/{id}/health` | Documentation health report |

### Example: end-to-end

```bash
BASE=http://127.0.0.1:8000/api/v1

# 1. Upload & start the pipeline
RESP=$(curl -s -X POST $BASE/projects \
  -F "name=Acme Backend" -F "description=demo" \
  -F "files=@service.md" -F "files=@api.json" -F "files=@schema.sql")
PROJ=$(echo "$RESP" | jq -r .data.project_id)
JOB=$(echo "$RESP"  | jq -r .data.job_id)

# 2. Watch progress (SSE)
curl -N $BASE/jobs/$JOB/stream

# 3. Search the generated knowledge
curl "$BASE/projects/$PROJ/search?q=how+are+refunds+handled"

# 4. Ask a question (SSE, streamed answer with sources)
curl -N "$BASE/projects/$PROJ/chat/stream?q=What+does+the+payment+service+depend+on%3F"
```

---

## 📁 Project structure

```
main.py                     App factory + lifespan (DB/dirs init) + uvicorn runner
app/
├── api/v1/                 Routers: projects, knowledge, graph, search, chat, insights, jobs
├── core/                   config, exceptions, logging
├── db/                     Async engine (+ sqlite-vec), ORM models, schema init
├── adapters/               Source parsers (markdown, markitdown, swagger, sql, zip)
├── pipeline/               7 stages + orchestrator (BackgroundTasks)
├── repositories/           All DB access / ORM queries
├── services/               LLM (Gemini), search, embeddings, graph, chat, insights, health…
└── schemas/                Pydantic request/response DTOs
utils/                      Pure helpers (response envelope, pagination)
frontend/                   Vanilla HTML/CSS/JS UI (served at /app, no build)
data/                       Runtime data (gitignored)
tests/                      pytest + httpx
```

---

## 🧑‍💻 Development

```bash
uv run ruff check .                        # lint
uv run mypy --explicit-package-bases .     # type-check
uv run pytest -v                           # tests
pre-commit install                         # ruff + mypy on commit
```

Engineering conventions (layering, error handling, naming) live in [`.github/copilot-instructions.md`](.github/copilot-instructions.md).

---

## 🗺️ Roadmap

- [x] **Phase 0** — Environment & skeleton
- [x] **Phase 1** — Ingestion (adapters, upload API)
- [x] **Phase 2** — Structure analysis & dependency graph
- [x] **Phase 3** — LLM pipeline (concept extraction → OKF pages)
- [x] **Phase 4** — Hybrid search & RAG chat
- [x] **Phase 5** — Job SSE, impact analysis, onboarding, health
- [x] **Phase 6** — Frontend (upload wizard, explorer, graph view, chat, health dashboard) — vanilla HTML/CSS/JS, served at `/app`
- [ ] **Phase 7** — Polish, packaging

See [`docs/implementation_plan.md`](docs/implementation_plan.md) for the full design, and [`docs/notes.md`](docs/notes.md) for engineering notes — architecture diagrams, data model, request flows, a file-by-file reference, related papers, and the scale roadmap.

> **LLM:** the entire pipeline runs on **Google Gemini** (`gemini-3.1-flash-lite` + `gemini-embedding-001`) via the `google-genai` SDK.

---

## 🤝 Contributing

Contributions are welcome! Please:

1. Fork and create a feature branch.
2. Keep changes surgical and match existing patterns.
3. Ensure `ruff`, `mypy`, and `pytest` pass before opening a PR.

---

## 📄 License

Released under the [MIT License](LICENSE).
