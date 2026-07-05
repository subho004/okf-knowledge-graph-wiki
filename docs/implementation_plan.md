# Company Knowledge Builder — Implementation Plan (POC)

> **Version:** 2.0 (POC Edition) | **Date:** 2026-06-22
> **Status:** Approved for Development
> **Scope:** Proof of Concept — everything on-device, manual upload only, zero external services

---

## Table of Contents

1. [Project Vision &amp; POC Scope](#1-project-vision--poc-scope)
2. [POC Stack Decision Log](#2-poc-stack-decision-log)
3. [Input Sources (Manual Upload)](#3-input-sources-manual-upload)
4. [System Architecture](#4-system-architecture)
5. [Processing Pipeline (7 Stages)](#5-processing-pipeline-7-stages)
6. [OKF Bundle Specification](#6-okf-bundle-specification)
7. [AI Feature Suite](#7-ai-feature-suite)
8. [Frontend UI Design](#8-frontend-ui-design)
9. [Tech Stack](#9-tech-stack)
10. [API Design](#10-api-design)
11. [Database Schema](#11-database-schema)
12. [File &amp; Folder Structure](#12-file--folder-structure)
13. [MVP Milestones](#13-mvp-milestones)
14. [Phase 2 — Production Upgrade Path](#14-phase-2--production-upgrade-path)

---

## 1. Project Vision & POC Scope

The **Company Knowledge Builder** transforms uploaded company knowledge artifacts into a structured, linked, AI-queryable **Open Knowledge Format (OKF)** bundle.

### What OKF Is

OKF (Open Knowledge Format, Google Cloud — June 2026) is a vendor-neutral spec for packaging organizational knowledge for AI agents:

- **Just Markdown files** in a directory — human and machine readable
- **YAML frontmatter** on every page (`type` required; `title`, `description`, `tags`, `timestamp` recommended)
- **Concept-centric** — one file = one concept (one service, one API endpoint, one DB table)
- **Graph-ready** — pages link to each other via standard Markdown links

### POC Goals

1. Upload a set of files (ZIP, PDF, DOCX, Swagger JSON, Markdown, etc.)
2. Extract, parse, and normalize all content
3. Analyze structure and build a dependency graph
4. Use `gemini-3.1-flash-lite` to extract concepts and generate OKF pages
5. Ask natural-language questions over the generated knowledge

### POC Non-Goals (deferred to Phase 2)

- ❌ Notion / Confluence / GitHub API integrations
- ❌ Docker / containerization
- ❌ Celery / Redis task queue
- ❌ PostgreSQL / pgvector / cloud storage
- ❌ Real-time collaboration or multi-user auth
- ❌ Neo4j / dedicated graph database

---

## 2. POC Stack Decision Log

| Concern               | Original Plan              | POC Decision                          | Reason                                                |
| --------------------- | -------------------------- | ------------------------------------- | ----------------------------------------------------- |
| Main database         | PostgreSQL                 | **SQLite + aiosqlite**          | Single file, zero config, already in ecosystem        |
| Vector search         | pgvector                   | **sqlite-vec extension**        | Same`.db` file, SIMD KNN, no extra process          |
| Keyword search        | BM25 (tantivy)             | **rank_bm25 (Python)**          | Pure Python, zero install                             |
| Graph storage         | NetworkX → Neo4j          | **NetworkX + `graph.json`**   | In-memory during run, serialized to file between runs |
| Task queue            | Celery + Redis             | **FastAPI `BackgroundTasks`** | No extra processes; asyncio is enough for POC         |
| File storage          | S3 / MinIO                 | **Local `./data/` folder**    | No server needed                                      |
| LLM                   | Flash + Pro (two-model)       | **`gemini-3.1-flash-lite` only**       | Single model for all stages                           |
| External integrations | Notion, Confluence, GitHub | **None — manual upload only**  | POC scope                                             |
| Infra                 | Docker, docker-compose     | **None — `python main.py`**  | Pure local dev                                        |

**Net result:** zero running services besides `uvicorn`. No Docker. No Redis. No Postgres.

```
Start the POC:
  $ pip install -r requirements.txt
  $ python main.py
  → http://localhost:8000
```

---

## 3. Input Sources (Manual Upload)

The user manually uploads files through the UI. No API keys required except the Gemini key.

```
┌─────────────────────────────────────────────────────────┐
│              SUPPORTED FILE TYPES (UPLOAD)              │
├───────────────────┬─────────────────────────────────────┤
│  Source Type      │  Parser                             │
├───────────────────┼─────────────────────────────────────┤
│  ZIP archive      │  stdlib zipfile → recursive scan    │
│  PDF              │  markitdown[pdf]                    │
│  DOCX / PPTX      │  markitdown[docx,pptx]              │
│  XLSX / CSV       │  markitdown[xlsx]                   │
│  Swagger JSON     │  Custom deterministic JSON parser   │
│  OpenAPI YAML     │  Custom deterministic YAML parser   │
│  SQL DDL          │  Regex-based DDL parser             │
│  Markdown / .txt  │  Pass-through with metadata scan    │
│  HTML             │  markitdown (html2text)             │
└───────────────────┴─────────────────────────────────────┘
```

### Parser Notes

**MarkItDown** (Microsoft, `pip install "markitdown[all]"`):

- Converts PDF, DOCX, PPTX, XLSX, HTML → clean Markdown preserving structure
- Token-efficient output designed specifically for LLMs
- Works completely offline after install

**Swagger / OpenAPI** — deterministic parsing (no LLM, no hallucination risk):

```python
import json, yaml
# Each path + method → one SourceDocument
# Each schema/component → one SourceDocument
# LLM only used for: generating descriptions, linking concepts
```

**ZIP archives** — extract, then recursively apply adapters to each file inside.

---

## 4. System Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                      BROWSER (React SPA)                             │
│  Upload UI  │  Job Status  │  Explorer  │  Graph View  │  Chat       │
└─────────────────────────────┬────────────────────────────────────────┘
                              │ HTTP / SSE (Server-Sent Events)
┌─────────────────────────────▼────────────────────────────────────────┐
│                    FastAPI (uvicorn, single process)                  │
│                                                                       │
│  POST /ingest      → accept files, enqueue BackgroundTask            │
│  GET  /jobs/{id}   → poll status from SQLite                         │
│  GET  /knowledge   → read OKF pages from SQLite                      │
│  GET  /graph       → serve graph.json                                │
│  POST /chat        → RAG query → stream SSE response                 │
│                                                                       │
│  [BackgroundTasks] → run 7-stage pipeline in asyncio                 │
└────────┬─────────────────────────────────────────────────────────────┘
         │ reads / writes
┌────────▼─────────────────────────────────────────────────────────────┐
│                         Local Filesystem                              │
│                                                                       │
│  data/                                                                │
│  ├── uploads/          ← raw uploaded files (temp)                   │
│  ├── projects/                                                        │
│  │   └── {project_id}/                                               │
│  │       ├── graph.json         ← NetworkX node-link serialization   │
│  │       └── knowledge/         ← generated OKF .md files            │
│  └── okf.db            ← SQLite: projects + jobs + pages + vectors   │
└──────────────────────────────────────────────────────────────────────┘

                     ↑ sqlite-vec extension loaded at startup
                       (vector KNN search inside same .db file)
```

### What Runs at Startup

```
python main.py
  │
  ├── FastAPI app created
  ├── SQLite + sqlite-vec loaded (creates okf.db if not exists)
  ├── Tables created via SQLAlchemy (if not exists)
  ├── data/ directories created if not exist
  └── Uvicorn starts on :8000
```

Nothing else. No other processes.

---

## 5. Processing Pipeline (7 Stages)

All stages run inside a **FastAPI `BackgroundTasks`** coroutine. Job status is written to SQLite after each stage so the frontend can poll or stream via SSE.

```
Upload files
     │
     ▼
[Stage 1] Source Adapter          → normalize all files to SourceDocument list
     │
     ▼
[Stage 2] Structure Analyzer      → detect languages, frameworks, services, APIs, DBs
     │
     ▼
[Stage 3] Dependency Graph        → build NetworkX DiGraph, save graph.json
     │
     ▼
[Stage 4] LLM Concept Extractor   → gemini-3.1-flash-lite structured output → ConceptPage list
     │
     ▼
[Stage 5] Knowledge Linker        → resolve wiki-links, verify cross-references
     │
     ▼
[Stage 6] OKF Page Generator      → write .md files + insert rows into okf_pages table
     │
     ▼
[Stage 7] Embedder & Indexer      → embed with Gemini, store in sqlite-vec; build BM25 index
     │
     ▼
  DONE → project.status = "complete"
```

### Stage 1 — Source Adapter

Goal: Accept heterogeneous files → produce a list of `SourceDocument` objects (each has normalized Markdown content + metadata).

```python
@dataclass
class SourceDocument:
    id: str
    source_type: str          # "zip" | "pdf" | "docx" | "swagger" | "markdown" | "sql" | ...
    filename: str
    raw_content: str          # normalized Markdown or text
    metadata: dict            # detected_language, page_count, etc.
```

**Per-type handling:**

- `ZIP` → extract to temp dir → recursively apply adapters to each inner file → list of SourceDocuments
- `PDF / DOCX / PPTX / XLSX / HTML` → `MarkItDown().convert(path).text_content`
- `Swagger JSON / YAML` → parse spec → one SourceDocument per path group + one per schema component
- `SQL DDL` → regex parse CREATE TABLE statements → one SourceDocument per table
- `Markdown / .txt` → read as-is, strip HTML if needed

### Stage 2 — Structure Analyzer

Goal: Build a `ProjectManifest` by scanning all SourceDocuments for patterns.

```python
@dataclass
class ProjectManifest:
    name: str
    languages: list[str]          # detected from file extensions / import patterns
    frameworks: list[str]         # detected from package.json, pyproject.toml, etc.
    services: list[str]           # detected from Dockerfile, docker-compose, directory names
    apis: list[str]               # from Swagger paths, route decorators
    databases: list[str]          # from ORM models, SQL DDL, connection strings
    queues: list[str]             # from Celery/Bull/Kafka references
    deployment_files: list[str]   # Dockerfile, k8s YAML, GitHub Actions
    detected_type: str            # "microservices" | "monolith" | "documentation" | "mixed"
```

Detection is **heuristic + regex** — no LLM needed at this stage. Fast and deterministic.

### Stage 3 — Dependency Graph Builder

Goal: Build a `networkx.DiGraph` capturing relationships between all detected entities.

```python
import networkx as nx
from networkx.readwrite import json_graph
import json

G = nx.DiGraph()

# Node types: service, api, database, queue, worker, concept, integration
G.add_node("payment-service", type="service", label="Payment Service", ...)
G.add_node("postgres-orders", type="database", label="PostgreSQL — orders", ...)
G.add_edge("payment-service", "postgres-orders", relationship="READS_FROM")

# Persist to disk
graph_data = json_graph.node_link_data(G)
with open(f"data/projects/{project_id}/graph.json", "w") as f:
    json.dump(graph_data, f, indent=2)
```

**Loading back:**

```python
with open(f"data/projects/{project_id}/graph.json") as f:
    data = json.load(f)
G = json_graph.node_link_graph(data)
```

Node attributes stored in the JSON include: `type`, `label`, `description`, `tags`, `okf_slug`, `criticality`.

### Stage 4 — LLM Concept Extractor

Goal: Use `gemini-3.1-flash-lite` with **structured output** (Pydantic + Gemini `response_schema`) to extract high-level concepts from each SourceDocument + ProjectManifest context.

**Model:** `gemini-3.1-flash-lite` — used for all LLM stages.

```python
from google import genai
from google.genai import types
from pydantic import BaseModel

client = genai.Client(api_key=settings.gemini_api_key)

class ConceptPage(BaseModel):
    type: Literal["service", "api", "database", "queue", "worker",
                  "playbook", "glossary", "architecture"]
    title: str
    description: str
    owner: str | None
    tags: list[str]
    responsibilities: list[str]
    dependencies: list[str]        # IDs/slugs of related concepts
    related_concepts: list[str]
    tech_stack: list[str]
    code_references: list[str]
    mermaid_diagram: str | None    # auto-generated sequence or flow diagram

response = await client.aio.models.generate_content(
    model="gemini-3.1-flash-lite",
    contents=f"Extract concepts from:\n{source_doc.raw_content}",
    config=types.GenerateContentConfig(
        system_instruction=f"Project context:\n{manifest_json}",
        thinking_config=types.ThinkingConfig(thinking_level="low"),
        response_mime_type="application/json",
        response_schema=ConceptPage,
    ),
)
concept = response.parsed
```

**Strategy:**

- Run one extraction pass per SourceDocument (chunked at 8k tokens if needed)
- Deduplicate overlapping concepts by title + type
- One concept = one future OKF page

### Stage 5 — Knowledge Linker

Goal: Wire up all `ConceptPage.dependencies` and `ConceptPage.related_concepts` into proper relative Markdown links.

- Build a slug → ConceptPage lookup map
- Replace string references (`"payment-service"`) with `[Payment Service](../services/payment.md)` links
- Create stub pages for any referenced slug that has no extracted concept
- Update `graph.json` with OKF slugs as node attributes (so clicking a node opens the right page)

### Stage 6 — OKF Page Generator

Goal: Write final OKF-compliant `.md` files to disk and insert rows into `okf_pages` SQLite table.

**Output template per page:**

```markdown
---
type: service
title: Payment Service
description: Handles payment authorization, processing, and refunds.
owner: Payments Team
tags:
  - payments
  - backend
tech_stack:
  - Python
  - FastAPI
timestamp: "2026-06-22T14:00:00Z"
freshness_score: 1.0
source_type: zip
---

# Payment Service

> Handles payment authorization, processing, and refunds.

## Responsibilities

- Authorize payments
- Process refunds with idempotency keys

## Dependencies

| Dependency | Type |
|-----------|------|
| [PostgreSQL — orders](../database/orders.md) | Database |
| [Redis Cache](../glossary/redis.md) | Cache |

## Related

- [Invoice Service](../services/invoice.md)
- [Retry Queue](../services/retry-queue.md)

## Architecture Diagram

```mermaid
sequenceDiagram
    Client->>+PaymentService: POST /payments
    PaymentService->>+PostgreSQL: Persist order
    PaymentService-->>-Client: 200 OK
```

## Code References

- `app/services/payment.py`
- `app/models/payment.py`

---

*Generated: 2026-06-22 | Freshness: 100%*

```

**Generated directory structure:**
```

data/projects/{id}/knowledge/
├── index.md
├── START_HERE.md
├── architecture/
│   └── overview.md
├── services/
│   └── payment.md
├── api/
│   └── authentication.md
├── database/
│   └── orders.md
├── queues/
│   └── payment-events.md
├── workers/
│   └── notification-worker.md
├── playbooks/
│   └── deployment.md
└── glossary/
    ├── redis.md
    └── kafka.md

```

### Stage 7 — Embedder & Indexer

Goal: Make OKF pages searchable via hybrid semantic + keyword search.

**Embeddings → sqlite-vec:**
```python
import sqlite_vec
from google import genai
from google.genai import types

# sqlite-vec loaded at app startup:
# db.enable_load_extension(True)
# sqlite_vec.load(db)

# Embed each page's content
response = await client.aio.models.embed_content(
    model="gemini-embedding-001",
    contents=page.content_md[:8000],
    config=types.EmbedContentConfig(output_dimensionality=1536),  # 1536 dims
)
embedding = response.embeddings[0].values

# Store in vec0 virtual table
db.execute(
    "INSERT INTO page_vectors(page_id, embedding) VALUES (?, ?)",
    [page.id, sqlite_vec.serialize_float32(embedding)]
)
```

**BM25 keyword index:**

```python
from rank_bm25 import BM25Okapi

# Built in-memory from all page content, serialized to JSON alongside graph.json
# Re-built on each project load (fast for POC scale)
```

**Hybrid retrieval (Reciprocal Rank Fusion):**

```python
def hybrid_search(query: str, project_id: str, k: int = 5) -> list[OKFPage]:
    bm25_results = bm25_search(query, project_id)
    vector_results = vector_search(query_embedding, project_id)
    return reciprocal_rank_fusion(bm25_results, vector_results, k=k)
```

---

## 6. OKF Bundle Specification

### YAML Frontmatter Schema

```yaml
---
# REQUIRED
type: service   # service | api | database | queue | worker | playbook | glossary | architecture

# RECOMMENDED
title: Payment Service
description: One-sentence description for AI retrieval

# OPTIONAL
owner: Payments Team
tags:
  - payments
  - backend
tech_stack:
  - Python
  - FastAPI
code_refs:
  - app/services/payment.py
criticality: high          # low | medium | high | critical

# AUTO-GENERATED
timestamp: "2026-06-22T14:00:00Z"
freshness_score: 1.0       # 0.0–1.0
source_type: zip
project_id: "proj_abc123"
---
```

### Freshness Score (POC version)

```
freshness_score = (
    0.5 × link_completeness      # ratio of dependencies that have pages
  + 0.3 × description_quality    # LLM-judged: specific (1.0) vs. generic (0.0)
  + 0.2 × has_code_refs          # 1.0 if code_refs populated, else 0.0
)
```

---

## 7. AI Feature Suite

### 7.1 Architecture Explorer (Q&A over OKF)

```
User: "Explain how authentication works"
  │
  ├── Hybrid search → top-k OKF pages relevant to "authentication"
  ├── Graph traversal → NetworkX: BFS from auth nodes → expand neighbors
  ├── Context window: fetched pages + graph neighborhood summary
  └── gemini-3.1-flash-lite → stream response citing OKF page slugs as sources
```

### 7.2 Impact Analysis

```
User: "What breaks if Payment Service changes?"
  │
  ├── Find "payment-service" node in NetworkX graph
  ├── Reverse-link traversal: all nodes that depend ON payment-service
  ├── BFS expand: transitive dependents
  └── gemini-3.1-flash-lite → ranked impact report with risk levels
```

### 7.3 Onboarding Learning Path

```
User: "Learning path for a new backend engineer"
  │
  ├── Topological sort of dependency graph (leaves = foundational)
  ├── Order: glossary → databases → services → APIs → deployment
  └── gemini-3.1-flash-lite → week-by-week reading plan with OKF links
```

### 7.4 Documentation Health

Auto-runs post-generation. Flags:

- Pages with no outgoing links (isolated concepts)
- Pages with descriptions < 30 words (stub)
- Services with no API pages (undocumented surface)
- Database tables not referenced by any service (orphaned data)

---

## 8. Frontend UI Design

**Tech:** React + Vite + TypeScript | Vanilla CSS | No Tailwind

### 8.1 Upload Wizard

```
Step 1 — Drop Files
┌──────────────────────────────────────────────────────┐
│  Supported: ZIP, PDF, DOCX, PPTX, XLSX,             │
│             Swagger JSON/YAML, SQL DDL, Markdown     │
│                                                      │
│  ╔════════════════════════════════════════════════╗  │
│  ║  Drag & drop files here, or click to browse   ║  │
│  ╚════════════════════════════════════════════════╝  │
│                                                      │
│  Added: [project.zip ×]  [api-spec.yaml ×]          │
└──────────────────────────────────────────────────────┘

Step 2 — Project Info
  Project name: _______________________
  Description:  _______________________

Step 3 — Review & Start
  [Start Processing]
```

### 8.2 Real-Time Job Progress (SSE)

```
Processing: "Acme Corp Backend"
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
[✓] Stage 1: Source Adapter         9 documents normalized
[✓] Stage 2: Structure Analyzer     Python/FastAPI monorepo detected
[✓] Stage 3: Dependency Graph       32 nodes, 58 edges
[⟳] Stage 4: LLM Concept Extractor  Processing services... (5/9)
[ ] Stage 5: Knowledge Linker
[ ] Stage 6: OKF Page Generator
[ ] Stage 7: Embedder & Indexer

ETA: ~2 min
```

### 8.3 Knowledge Explorer

- **Left sidebar:** tree of OKF pages by category (services, APIs, databases, etc.)
- **Main pane:** rendered OKF Markdown (react-markdown + mermaid.js)
- **Clickable wikilinks** navigate between pages
- **Freshness badge** color-coded (green ≥ 80%, yellow ≥ 50%, red < 50%)
- **Copy as Markdown** button

### 8.4 Dependency Graph (React Flow)

- Nodes color-coded by type:
  - 🔵 Services | 🟠 Databases | 🟣 Queues | 🟢 APIs | ⚪ Glossary
- Edges labeled: `CALLS`, `READS_FROM`, `PUBLISHES_TO`, `USES`
- **Click node** → opens OKF page in side panel
- **Filter panel** → show/hide node types
- **Impact mode** → highlight all nodes transitively dependent on selected node
- **dagre auto-layout** for clean hierarchical positioning

### 8.5 AI Chat Interface

```
╔══════════════════════════════════════════════════════╗
║  🤖 Ask about this knowledge base...                 ║
╠══════════════════════════════════════════════════════╣
║                                                      ║
║  You: What does the payment service depend on?       ║
║                                                      ║
║  AI: The Payment Service depends on three            ║
║      components: [PostgreSQL — orders](database/...  ║
║      for persisting order records, [Redis Cache]...  ║
║                                                      ║
║  Sources: payment.md · orders.md · redis.md          ║
║                                                      ║
╚══════════════════════════════════════════════════════╝
  [Type your question...]                    [Send ↵]
```

- SSE streaming response
- Source citations with clickable links to OKF pages
- Suggested follow-up questions

### 8.6 Documentation Health Dashboard

```
Health Score: 74%

Coverage  ██████████░ 91%    Links  ████████░░ 78%    Freshness  ███████░░░ 72%

⚠ Issues (5):
  · 2 services have no API documentation
  · "Retry Queue" description is too short (< 30 words)
  · 3 database tables not referenced by any service

Recommended Actions:
  → Auto-generate stub pages for undocumented APIs   [Fix]
```

---

## 9. Tech Stack

### Backend

| Layer            | Technology                                | Notes                                                                           |
| ---------------- | ----------------------------------------- | ------------------------------------------------------------------------------- |
| Framework        | **FastAPI ≥ 0.136**                | Async REST + SSE streaming                                                      |
| ASGI Server      | **Uvicorn**                         | Single process, no gunicorn needed for POC                                      |
| Database         | **SQLite** via **aiosqlite**  | `sqlite+aiosqlite:///./data/okf.db`                                           |
| ORM              | **SQLAlchemy 2.0** (async)          | Already in requirements.txt                                                     |
| Vector search    | **sqlite-vec**                      | Loaded as extension into the same SQLite connection                             |
| Keyword search   | **rank_bm25**                       | Pure Python, in-memory, serialized to JSON                                      |
| Graph            | **NetworkX**                        | In-memory DiGraph, persisted as`graph.json` via `json_graph.node_link_data` |
| Document parser  | **markitdown[all]**                 | PDF/DOCX/PPTX/XLSX/HTML → Markdown                                             |
| OpenAPI parser   | **pyyaml** + stdlib `json`        | Deterministic, no LLM needed                                                    |
| LLM              | **google-genai** (gemini-3.1-flash-lite)           | Structured output via`generate_content` + `response_schema`                            |
| Embeddings       | **google-genai** (gemini-embedding-001) | 1536 dims, stored in sqlite-vec                                                 |
| Validation       | **Pydantic v2**                     | Already in requirements.txt                                                     |
| Background tasks | **FastAPI BackgroundTasks**         | No Celery, no Redis                                                             |
| File storage     | **Local filesystem** (`./data/`)  | `pathlib.Path` operations only                                                |

### Frontend

| Layer     | Technology                                      | Notes                         |
| --------- | ----------------------------------------------- | ----------------------------- |
| Framework | **React 19 + Vite**                       | SPA                           |
| Language  | **TypeScript**                            |                               |
| Routing   | **React Router v7**                       |                               |
| Graph viz | **React Flow** + **dagre**          | Dependency graph              |
| Markdown  | **react-markdown** + **remark-gfm** | OKF page renderer             |
| Diagrams  | **mermaid.js**                            | Sequence/flow/entity diagrams |
| State     | **Zustand**                               | Lightweight                   |
| HTTP      | **TanStack Query**                        | Server state + caching        |
| Streaming | `EventSource` (SSE)                           | Chat + job status             |
| Upload    | **react-dropzone**                        | Drag-and-drop                 |
| Styling   | **Vanilla CSS** + CSS variables           | No Tailwind                   |
| Icons     | **Lucide React**                          |                               |
| Fonts     | **Inter** (Google Fonts)                  |                               |

### New Dependencies to Add to requirements.txt

```
# Document parsing
markitdown[all]>=0.1.0

# Graph
networkx>=3.3

# Vector search (SQLite extension)
sqlite-vec>=0.1.0

# Keyword search
rank-bm25>=0.2.2

# LLM
google-genai>=1.20.0

# Async SQLite
aiosqlite>=0.20.0

# YAML (for OpenAPI parsing)
pyyaml>=6.0.1
```

---

## 10. API Design

### Ingest

```
POST   /api/v1/projects                    → create project + start pipeline
         body: multipart/form-data
               files: File[]
               name: str
               description: str

GET    /api/v1/jobs/{job_id}               → poll job status (JSON)
GET    /api/v1/jobs/{job_id}/stream        → SSE stream of job progress events
```

### Knowledge

```
GET    /api/v1/projects                    → list all projects
GET    /api/v1/projects/{id}               → project details + health score
GET    /api/v1/projects/{id}/pages         → list OKF pages (paginated, filterable by type)
GET    /api/v1/projects/{id}/pages/{slug}  → single OKF page (markdown + frontmatter)
GET    /api/v1/projects/{id}/graph         → NetworkX node-link JSON
GET    /api/v1/projects/{id}/health        → documentation health report
DELETE /api/v1/projects/{id}               → delete project + all data
```

### Search

```
GET    /api/v1/projects/{id}/search?q={query}           → hybrid search (default)
GET    /api/v1/projects/{id}/search?q={query}&mode=bm25 → keyword only
GET    /api/v1/projects/{id}/search?q={query}&mode=vec  → vector only
```

### AI Features

```
POST   /api/v1/projects/{id}/chat               → start chat turn
GET    /api/v1/projects/{id}/chat/stream        → SSE response stream
POST   /api/v1/projects/{id}/impact/{slug}      → impact analysis for a page
POST   /api/v1/projects/{id}/onboarding         → generate learning path
```

### Job Progress SSE Event Shape

```json
{
  "event": "progress",
  "data": {
    "stage": 4,
    "stage_name": "LLM Concept Extractor",
    "stage_progress": 0.55,
    "current_item": "Extracting: PaymentService",
    "items_done": 5,
    "items_total": 9,
    "eta_seconds": 90
  }
}
```

```json
{ "event": "complete", "data": { "project_id": "proj_abc" } }
```

```json
{ "event": "error", "data": { "message": "Stage 4 failed: Gemini timeout" } }
```

---

## 11. Database Schema (SQLite)

> SQLite syntax. Tables created automatically on startup via SQLAlchemy `metadata.create_all()`.
> No Alembic needed for POC — just drop and recreate during development.

```sql
-- Projects
CREATE TABLE IF NOT EXISTS projects (
    id           TEXT PRIMARY KEY,          -- UUID as text
    name         TEXT NOT NULL,
    description  TEXT DEFAULT '',
    status       TEXT DEFAULT 'pending',    -- pending | processing | complete | error
    health_score REAL DEFAULT 0.0,
    created_at   TEXT DEFAULT (datetime('now')),
    updated_at   TEXT DEFAULT (datetime('now'))
);

-- Ingestion Jobs
CREATE TABLE IF NOT EXISTS ingest_jobs (
    id           TEXT PRIMARY KEY,
    project_id   TEXT REFERENCES projects(id) ON DELETE CASCADE,
    status       TEXT DEFAULT 'pending',    -- pending | processing | complete | error
    stage        INTEGER DEFAULT 0,         -- 0-7
    stage_name   TEXT DEFAULT '',
    progress     REAL DEFAULT 0.0,          -- 0.0-1.0 within current stage
    current_item TEXT DEFAULT '',
    items_done   INTEGER DEFAULT 0,
    items_total  INTEGER DEFAULT 0,
    error_msg    TEXT,
    started_at   TEXT,
    completed_at TEXT,
    created_at   TEXT DEFAULT (datetime('now'))
);

-- Source Documents (pre-processing)
CREATE TABLE IF NOT EXISTS source_documents (
    id           TEXT PRIMARY KEY,
    project_id   TEXT REFERENCES projects(id) ON DELETE CASCADE,
    source_type  TEXT NOT NULL,             -- zip | pdf | docx | swagger | markdown | sql
    filename     TEXT NOT NULL,
    file_path    TEXT NOT NULL,             -- path inside ./data/uploads/
    raw_markdown TEXT,                      -- normalized markdown content
    metadata     TEXT DEFAULT '{}',         -- JSON string
    created_at   TEXT DEFAULT (datetime('now'))
);

-- OKF Knowledge Pages
CREATE TABLE IF NOT EXISTS okf_pages (
    id              TEXT PRIMARY KEY,
    project_id      TEXT REFERENCES projects(id) ON DELETE CASCADE,
    slug            TEXT NOT NULL,          -- e.g. "services/payment"
    type            TEXT NOT NULL,          -- service | api | database | ...
    title           TEXT NOT NULL,
    description     TEXT DEFAULT '',
    content_md      TEXT NOT NULL,          -- full OKF page markdown
    frontmatter     TEXT DEFAULT '{}',      -- JSON of parsed YAML frontmatter
    tags            TEXT DEFAULT '[]',      -- JSON array of strings
    freshness_score REAL DEFAULT 1.0,
    file_path       TEXT,                   -- path to .md file on disk
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now')),
    UNIQUE(project_id, slug)
);

CREATE INDEX IF NOT EXISTS idx_okf_pages_project ON okf_pages(project_id);
CREATE INDEX IF NOT EXISTS idx_okf_pages_type ON okf_pages(project_id, type);

-- Graph Edges (mirror of graph.json for SQL queries)
CREATE TABLE IF NOT EXISTS graph_edges (
    id             TEXT PRIMARY KEY,
    project_id     TEXT REFERENCES projects(id) ON DELETE CASCADE,
    source_slug    TEXT NOT NULL,
    target_slug    TEXT NOT NULL,
    relationship   TEXT NOT NULL            -- CALLS | READS_FROM | PUBLISHES_TO | USES
);

-- Chat History
CREATE TABLE IF NOT EXISTS chat_messages (
    id         TEXT PRIMARY KEY,
    project_id TEXT REFERENCES projects(id) ON DELETE CASCADE,
    session_id TEXT NOT NULL,
    role       TEXT NOT NULL,               -- user | assistant
    content    TEXT NOT NULL,
    sources    TEXT DEFAULT '[]',           -- JSON array of page slugs
    created_at TEXT DEFAULT (datetime('now'))
);

-- sqlite-vec virtual table (created after loading extension)
-- Note: must use CREATE VIRTUAL TABLE, not regular CREATE TABLE
-- Created separately in db init code:
-- CREATE VIRTUAL TABLE IF NOT EXISTS page_vectors USING vec0(
--     page_id TEXT,
--     embedding FLOAT[1536]
-- )
```

---

## 12. File & Folder Structure

```
okf+llm wiki/
├── main.py                              ← FastAPI app entrypoint (python main.py)
├── requirements.txt                     ← Python dependencies
├── .env.sample                          ← GEMINI_API_KEY=... template
├── .env                                 ← gitignored, your actual key
│
├── app/
│   ├── api/
│   │   └── v1/
│   │       ├── router.py               ← mount all route groups
│   │       ├── ingest.py               ← POST /projects (upload + start pipeline)
│   │       ├── projects.py             ← CRUD for projects
│   │       ├── knowledge.py            ← OKF page read endpoints
│   │       ├── search.py               ← hybrid search endpoint
│   │       ├── graph.py                ← serve graph.json
│   │       ├── chat.py                 ← SSE chat stream
│   │       └── jobs.py                 ← job status + SSE progress stream
│   │
│   ├── core/
│   │   ├── config.py                   ← Settings (GEMINI_API_KEY, DATA_DIR, etc.)
│   │   ├── exceptions.py               ← custom error classes
│   │   └── logging.py                  ← structured logging
│   │
│   ├── db/
│   │   ├── base.py                     ← SQLAlchemy async engine (aiosqlite)
│   │   │                                  + sqlite-vec extension loading
│   │   ├── models.py                   ← ORM models (Project, IngestJob, OKFPage, etc.)
│   │   └── init.py                     ← create_all tables + vec0 virtual table
│   │
│   ├── pipeline/                       ← 7-stage processing pipeline
│   │   ├── orchestrator.py             ← runs stages, updates job status in SQLite
│   │   ├── stage1_adapter.py           ← source adapter (markitdown, zip, swagger, sql)
│   │   ├── stage2_analyzer.py          ← project manifest builder
│   │   ├── stage3_graph.py             ← NetworkX graph builder + graph.json writer
│   │   ├── stage4_extractor.py         ← gemini-3.1-flash-lite structured concept extraction
│   │   ├── stage5_linker.py            ← wiki-link resolver
│   │   ├── stage6_generator.py         ← OKF .md file writer + DB insert
│   │   └── stage7_indexer.py           ← sqlite-vec embedder + BM25 indexer
│   │
│   ├── adapters/                       ← file-type-specific parsers
│   │   ├── base.py                     ← AbstractAdapter protocol
│   │   ├── zip_adapter.py              ← extract ZIP, apply adapters recursively
│   │   ├── markitdown_adapter.py       ← PDF/DOCX/PPTX/XLSX/HTML → Markdown
│   │   ├── swagger_adapter.py          ← OpenAPI JSON/YAML deterministic parser
│   │   ├── sql_adapter.py              ← SQL DDL / Prisma schema parser
│   │   └── markdown_adapter.py         ← plain .md / .txt pass-through
│   │
│   ├── services/
│   │   ├── llm.py                      ← Gemini client wrapper (gemini-3.1-flash-lite)
│   │   ├── embeddings.py               ← Gemini embeddings + sqlite-vec storage
│   │   ├── search.py                   ← hybrid search (BM25 + vec + RRF)
│   │   ├── graph.py                    ← NetworkX load/save + traversal helpers
│   │   └── freshness.py                ← freshness score calculator
│   │
│   └── schemas/
│       ├── project.py                  ← Pydantic models for API request/response
│       ├── okf_page.py
│       ├── graph.py
│       ├── chat.py
│       └── job.py
│
├── frontend/                           ← React + Vite SPA
│   ├── index.html
│   ├── vite.config.ts
│   ├── package.json
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── pages/
│       │   ├── Home.tsx                ← project list
│       │   ├── Upload.tsx              ← upload wizard
│       │   ├── Processing.tsx          ← SSE job progress
│       │   ├── Explorer.tsx            ← OKF page browser + reader
│       │   ├── GraphView.tsx           ← React Flow dependency graph
│       │   ├── Chat.tsx                ← AI chat (SSE streaming)
│       │   └── Health.tsx              ← documentation health dashboard
│       ├── components/
│       │   ├── UploadWizard/
│       │   ├── KnowledgeSidebar/
│       │   ├── OKFPageRenderer/        ← react-markdown + mermaid.js
│       │   ├── DependencyGraph/        ← React Flow + dagre layout
│       │   ├── ChatPanel/
│       │   └── HealthDashboard/
│       ├── hooks/
│       │   ├── useSSE.ts               ← generic SSE hook (job progress + chat)
│       │   ├── useHybridSearch.ts
│       │   └── useGraphData.ts
│       ├── store/
│       │   └── useProjectStore.ts      ← Zustand project state
│       └── styles/
│           ├── index.css               ← design tokens + global styles
│           ├── components.css
│           └── typography.css
│
├── data/                               ← gitignored, all runtime data
│   ├── okf.db                          ← SQLite database (+ sqlite-vec)
│   ├── uploads/                        ← temp uploaded files
│   └── projects/
│       └── {project_id}/
│           ├── graph.json              ← NetworkX node-link format
│           └── knowledge/              ← generated OKF .md files
│
├── docs/
│   ├── Company_Knowledge_Builder_OKF_Project_Idea.txt
│   └── implementation_plan.md          ← this file
│
└── tests/
    ├── test_adapters/
    ├── test_pipeline/
    └── test_api/
```

---

## 13. MVP Milestones

### Phase 0 — Environment & Skeleton (Days 1–2)

- [ ] Update `requirements.txt` with new deps (markitdown, networkx, sqlite-vec, rank-bm25, google-genai, aiosqlite, pyyaml)
- [ ] Update `.env.sample` → add `GEMINI_API_KEY`, `DATA_DIR=./data`
- [ ] Set up SQLite + sqlite-vec init in `app/db/base.py` (load extension, create vec0 table)
- [ ] Create all SQLAlchemy ORM models
- [ ] Create `data/` folder structure on startup
- [ ] Scaffold all pipeline stage files as stubs
- [ ] Scaffold all adapter files as stubs

### Phase 1 — Ingestion (Days 3–5)

- [ ] `zip_adapter.py` — extract, detect project type, enumerate files
- [ ] `markitdown_adapter.py` — PDF/DOCX/PPTX/XLSX → Markdown
- [ ] `swagger_adapter.py` — parse OpenAPI JSON/YAML → SourceDocuments
- [ ] `sql_adapter.py` — parse CREATE TABLE statements → SourceDocuments
- [ ] `markdown_adapter.py` — pass-through for .md/.txt
- [ ] `stage1_adapter.py` — orchestrate adapters, write SourceDocuments to DB
- [ ] `POST /api/v1/projects` — accept files, save to `data/uploads/`, trigger background pipeline

### Phase 2 — Analysis & Graph (Days 6–8)

- [ ] `stage2_analyzer.py` — build ProjectManifest (heuristic, no LLM)
- [ ] `stage3_graph.py` — build NetworkX DiGraph, serialize to `graph.json`
- [ ] `GET /api/v1/projects/{id}/graph` — serve graph.json

### Phase 3 — LLM Pipeline (Days 9–12)

- [ ] `llm.py` — AsyncGemini client wrapper with retry + timeout
- [ ] `stage4_extractor.py` — gemini-3.1-flash-lite structured output per SourceDocument
- [ ] `stage5_linker.py` — slug resolution + wikilink injection
- [ ] `stage6_generator.py` — write .md files + insert okf_pages rows

### Phase 4 — Search & Chat (Days 13–15)

- [ ] `embeddings.py` — embed pages with gemini-embedding-001 → sqlite-vec
- [ ] `stage7_indexer.py` — BM25 build + store; vector embed + store
- [ ] `search.py` — BM25 + vector KNN + RRF fusion
- [ ] `GET /api/v1/projects/{id}/search` — hybrid search endpoint
- [ ] `chat.py` — RAG pipeline: hybrid search → graph context → gemini-3.1-flash-lite stream → SSE

### Phase 5 — SSE & Job Status (Day 16)

- [ ] `GET /api/v1/jobs/{id}/stream` — SSE endpoint polling SQLite every 500ms
- [ ] `orchestrator.py` — update `ingest_jobs` table after each stage completes
- [ ] Impact analysis endpoint
- [ ] Freshness score calculation post-generation

### Phase 6 — Frontend (Days 17–24)

- [ ] Scaffold React + Vite + TypeScript project in `frontend/`
- [ ] CSS design system (dark mode, Inter font, CSS variables)
- [ ] Upload wizard with drag-and-drop (react-dropzone)
- [ ] SSE job progress panel (useSSE hook)
- [ ] Knowledge explorer: sidebar tree + OKF page renderer + Mermaid
- [ ] Dependency graph: React Flow + dagre + color-coded nodes + impact mode
- [ ] AI chat panel: SSE streaming + source citations
- [ ] Documentation health dashboard

### Phase 7 — Polish & Testing (Days 25–28)

- [ ] End-to-end test: upload a real project ZIP → explore the generated knowledge
- [ ] Unit tests for adapters (markitdown, swagger, sql)
- [ ] Unit tests for pipeline stages
- [ ] Error handling: partial failures gracefully degrade (stages can be skipped)
- [ ] README with setup instructions

---

## 14. Phase 2 — Production Upgrade Path

When moving beyond POC, each component has a direct upgrade:

| POC Component           | Production Upgrade                              | Effort                                              |
| ----------------------- | ----------------------------------------------- | --------------------------------------------------- |
| SQLite                  | PostgreSQL + pgvector                           | Medium — change connection string + migrate schema |
| NetworkX + JSON         | Neo4j (you have it) or FalkorDB                 | Medium — swap`graph.py` service layer            |
| FastAPI BackgroundTasks | Celery + Redis                                  | Medium — wrap pipeline stages as Celery tasks      |
| Local filesystem        | S3 / MinIO                                      | Low — add boto3, swap`storage.py`                |
| gemini-3.1-flash-lite only       | gemini-3.1-flash-lite (extraction) + gemini-3.1-pro (synthesis) | Low — add synthesis pass in stage 4                |
| Manual upload           | Notion / Confluence / GitHub adapters           | High — new adapters per source                     |
| Single user             | Auth + multi-tenant + ACL                       | High                                                |
| No monitoring           | Flower + Prometheus                             | Low                                                 |

---

*This plan is for the POC phase. No Docker, no Redis, no external integrations — just `python main.py`.*
