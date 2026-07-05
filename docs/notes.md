# Company Knowledge Builder — Engineering Notes

> A deep-dive companion to the [README](../README.md) and the
> [implementation plan](implementation_plan.md). This document explains **why**
> the system exists, **how** it works end to end, **what** every file does, and
> **where** it can go next.

**Version:** POC 2.0 · **Stack:** FastAPI · SQLite + sqlite‑vec · NetworkX · Google Gemini
**Demo dataset:** [Weaveworks Sock Shop](https://github.com/microservices-demo/microservices-demo) (see [`examples/sock-shop/`](../examples/sock-shop))

---

## Table of Contents

1. [Motivation](#1-motivation)
2. [What is OKF?](#2-what-is-okf)
3. [History &amp; Context](#3-history--context)
4. [System Architecture](#4-system-architecture)
5. [The 7-Stage Pipeline](#5-the-7-stage-pipeline)
6. [Data Model](#6-data-model)
7. [Retrieval &amp; RAG](#7-retrieval--rag)
8. [AI Feature Suite](#8-ai-feature-suite)
9. [Frontend](#9-frontend)
10. [File-by-File Reference](#10-file-by-file-reference)
11. [Request Flows](#11-request-flows)
12. [Charts &amp; Numbers](#12-charts--numbers)
13. [Design Decisions &amp; Trade-offs](#13-design-decisions--trade-offs)
14. [Related Work, Papers &amp; Articles](#14-related-work-papers--articles)
15. [Future Improvements &amp; Scale](#15-future-improvements--scale)
16. [References](#16-references)

---

## 1. Motivation

Engineering knowledge is scattered across READMEs, wikis, Swagger files, SQL
schemas, PDFs, and slide decks. When a new large-language-model agent (or a new
human hire) needs to reason about "how the payment service works" or "what
breaks if we change the orders table," that context is fragmented, stale, and
un-linked.

The **Company Knowledge Builder** ingests those heterogeneous artifacts and
produces a single, structured, **linked, AI-queryable** knowledge base in the
**Open Knowledge Format (OKF)** — a directory of Markdown pages that both humans
and agents can read, plus a dependency graph and a hybrid search/chat layer on
top.

The core thesis mirrors Google Cloud's framing of OKF: *"AI is only as smart as
the context we give it."* [[1]](#ref-1) This project automates the production of
that context.

**Design pillars**

- **Local-first & zero-ops** — one `python main.py`, no Docker/Redis/Postgres required for the POC.
- **Deterministic where possible** — parsing, structure detection, and graph building use no LLM (no hallucination risk); the LLM is reserved for concept synthesis and Q&A.
- **Portable output** — the generated bundle is plain Markdown (OKF), not locked into any database.

---

## 2. What is OKF?

**Open Knowledge Format (OKF)** is a vendor-neutral specification published by
**Google Cloud on 12 June 2026 (v0.1)** [[1]](#ref-1)[[2]](#ref-2) that
formalizes the "LLM-wiki" pattern into a portable format:

- Knowledge is a **directory of Markdown files** — human- and machine-readable.
- Every page carries **YAML frontmatter**; the only *required* field is `type`, with `title`, `description`, `tags`, and `timestamp` recommended [[2]](#ref-2).
- The unit of knowledge is a **concept** — one file = one concept (a service, an API endpoint, a DB table, or an abstract idea like a metric).
- Concepts **link to each other with standard Markdown links**, turning the directory into a graph — richer than the tree implied by the filesystem [[3]](#ref-3).
- Intentionally minimal: **no schema registry, no central authority, no required SDK**.

This project is a concrete *generator + reader* for OKF bundles. The frontmatter
we emit (see [OKF Bundle Spec](implementation_plan.md#6-okf-bundle-specification))
is a superset of the OKF minimum, adding `freshness_score`, `tech_stack`, and
`code_refs`.

---

## 3. History & Context

The system sits at the intersection of three lines of work:

```mermaid
timeline
    title Lineage of the Company Knowledge Builder
    2009 : BM25 formalized : Reciprocal Rank Fusion (SIGIR)
    2020 : RAG (Lewis et al., NeurIPS) — ground LLMs in retrieved docs
    2024 : GraphRAG (Microsoft) : sqlite-vec v0.1.0 : MarkItDown (Microsoft)
    2026 : OKF v0.1 (Google Cloud) : Company Knowledge Builder (this project)
```

Where classic RAG retrieves flat chunks [[4]](#ref-4) and GraphRAG builds an
entity graph for global reasoning [[7]](#ref-7), this project produces a
**human-auditable OKF bundle** *and* a dependency graph *and* a hybrid
retrieval layer — all running locally.

### Project phases (as built)

| Phase | Scope | Status |
|------:|-------|:------:|
| 0 | Environment, SQLite + sqlite‑vec, models, skeleton | ✅ |
| 1 | Ingestion: 5 adapters + upload API | ✅ |
| 2 | Structure analysis + dependency graph | ✅ |
| 3 | LLM pipeline: concept extraction → linked OKF pages | ✅ |
| 4 | Hybrid search + RAG chat (SSE) | ✅ |
| 5 | Job SSE, impact analysis, onboarding, health | ✅ |
| 6 | Frontend (vanilla HTML/CSS/JS at `/app`) | ✅ |
| 7 | Polish, docs, packaging | ✅ |

---

## 4. System Architecture

```mermaid
flowchart TB
    subgraph Browser["Browser — vanilla SPA at /app"]
        UI["Upload · Explorer · Graph · Chat · Health"]
    end
    subgraph API["FastAPI (uvicorn, single process)"]
        R["Routes (api/v1)"]
        S["Services"]
        Repo["Repositories"]
        BG["BackgroundTasks → 7-stage pipeline"]
        LLM["GeminiService (google-genai)"]
    end
    subgraph Store["Local filesystem (data/)"]
        DB[("okf.db<br/>SQLite + sqlite-vec")]
        FS["projects/{id}/<br/>graph.json + knowledge/*.md"]
        UP["uploads/"]
    end

    UI -->|HTTP / SSE| R
    R --> S --> Repo --> DB
    S --> BG
    BG --> LLM
    LLM -->|generate + embed| Gemini["Google Gemini API"]
    BG --> FS
    S --> FS
    R -->|static| UI
```

**Layering (SoC).** Routes parse input and shape responses; services
orchestrate use-cases; repositories own all ORM access; adapters are pure
parsers; the pipeline coordinates stages; `utils/` holds stateless helpers.
Sessions are injected via `Depends()` — except the background pipeline, which
owns its own session because it runs after the HTTP response is sent.

**What runs at startup** (`main.py` lifespan): create `data/` dirs → create ORM
tables → create the `page_vectors` vec0 virtual table. Nothing else.

---

## 5. The 7-Stage Pipeline

All stages run inside a FastAPI `BackgroundTasks` coroutine. Job status is
written to SQLite after each stage so the browser can stream progress via SSE.

```mermaid
flowchart LR
    U[Upload files] --> S1
    S1["1 · Source Adapter<br/>files → SourceDocuments"] --> S2
    S2["2 · Structure Analyzer<br/>heuristic ProjectManifest"] --> S3
    S3["3 · Dependency Graph<br/>NetworkX → graph.json"] --> S4
    S4["4 · Concept Extractor<br/>Gemini structured output"]:::llm --> S5
    S5["5 · Knowledge Linker<br/>wiki-links + stubs"] --> S6
    S6["6 · OKF Generator<br/>.md files + okf_pages"] --> S7
    S7["7 · Embedder & Indexer<br/>Gemini → sqlite-vec"]:::llm --> D[complete]
    classDef llm fill:#3a5bbf,stroke:#5b8cff,color:#fff;
```

| # | Stage | Input → Output | LLM | Key file |
|--:|-------|----------------|:---:|----------|
| 1 | Source Adapter | uploaded files → `SourceDocument[]` | — | `pipeline/stage1_adapter.py` |
| 2 | Structure Analyzer | docs → `ProjectManifest` (languages, services, DBs, queues, APIs) | — | `pipeline/stage2_analyzer.py` |
| 3 | Dependency Graph | manifest + docs → `DiGraph` + `graph.json` + `graph_edges` | — | `pipeline/stage3_graph.py` |
| 4 | Concept Extractor | each doc → `ConceptPage` (dedup by type+title) | ✅ | `pipeline/stage4_extractor.py` |
| 5 | Knowledge Linker | concepts → slugs + resolved links + stub pages | — | `pipeline/stage5_linker.py` |
| 6 | OKF Generator | resolved concepts → `.md` files + `okf_pages` rows + `index.md` | — | `pipeline/stage6_generator.py` |
| 7 | Embedder & Indexer | pages → embeddings in `page_vectors` (BM25 built on demand) | ✅ | `pipeline/stage7_indexer.py` |

**Adapter dispatch (Stage 1).** Each file is routed to the first matching
adapter; ZIPs are extracted (zip-slip-safe) and their contents parsed
recursively.

```mermaid
flowchart TD
    F{file type?} -->|.zip| Z[extract → recurse]
    F -->|.json/.yaml| SW[SwaggerAdapter<br/>OpenAPI → path & schema docs]
    F -->|.sql/.ddl| SQ[SqlAdapter<br/>CREATE TABLE → table docs]
    F -->|.pdf/.docx/.pptx/.xlsx/.html| MK[MarkItDownAdapter]
    F -->|.md/.txt| MD[MarkdownAdapter]
    SW & SQ & MK & MD --> O[SourceDocument list]
    Z --> F
```

---

## 6. Data Model

SQLite schema (UUID-as-TEXT keys, timestamps as `datetime('now')` strings — a
shape that ports cleanly to Postgres in Phase 2).

```mermaid
erDiagram
    projects ||--o{ ingest_jobs : has
    projects ||--o{ source_documents : has
    projects ||--o{ okf_pages : has
    projects ||--o{ graph_edges : has
    projects ||--o{ chat_messages : has

    projects {
        text id PK
        text name
        text status
        real health_score
    }
    ingest_jobs {
        text id PK
        int stage
        text status
        real progress
    }
    source_documents {
        text id PK
        text source_type
        text raw_markdown
    }
    okf_pages {
        text id PK
        text slug
        text type
        text content_md
        real freshness_score
    }
    graph_edges {
        text id PK
        text source_slug
        text target_slug
        text relationship
    }
    chat_messages {
        text id PK
        text role
        text content
    }
```

Plus a **`sqlite-vec` virtual table** (not an ORM model):

```sql
CREATE VIRTUAL TABLE page_vectors USING vec0(
    page_id TEXT, project_id TEXT, embedding FLOAT[1536]
);
```

Two artifacts live on the filesystem, not in SQL: `graph.json` (NetworkX
node-link serialization) and the `knowledge/*.md` OKF bundle.

---

## 7. Retrieval & RAG

Search fuses **sparse** (BM25 keyword) and **dense** (semantic vector) rankings
with **Reciprocal Rank Fusion** — the standard hybrid-search fusion from Cormack,
Clarke & Büttcher, SIGIR 2009 [[5]](#ref-5)[[6]](#ref-6):

$$\text{RRF}(d) = \sum_{r \in \text{rankers}} \frac{1}{k + \text{rank}_r(d)}, \quad k = 60$$

- **Sparse:** `rank_bm25.BM25Okapi`, rebuilt in-memory per query (cheap at POC scale) [[9]](#ref-9).
- **Dense:** `gemini-embedding-001` (1536-dim) stored in `sqlite-vec`; query uses `task_type=RETRIEVAL_QUERY` so query/document vectors share a space [[8]](#ref-8)[[10]](#ref-10).
- **Fusion:** documents ranked highly by *both* rankers win.

**RAG chat** adds a graph-aware twist on top of vanilla RAG [[4]](#ref-4): after
hybrid retrieval, it pulls the **graph neighborhood** of the retrieved pages
(relationships from `graph.json`) into the context — a lightweight take on the
GraphRAG idea [[7]](#ref-7) — then streams the Gemini answer over SSE with page-slug
citations.

---

## 8. AI Feature Suite

| Feature | Deterministic step | LLM step | Endpoint |
|---------|--------------------|----------|----------|
| **Q&A chat** | hybrid search + graph neighborhood | streamed grounded answer w/ citations | `GET …/chat/stream` |
| **Impact analysis** | `nx.ancestors()` = transitive dependents | ranked risk report (structured) | `POST …/impact/{slug}` |
| **Onboarding** | foundational-first ordering (glossary→db→service→api) | week-by-week learning path | `POST …/onboarding` |
| **Doc health** | coverage / link / freshness metrics + issues | — (fully deterministic) | `GET …/health` |

**Freshness score** (plan §6): `0.5·link_completeness + 0.3·description_quality + 0.2·has_code_refs`.

---

## 9. Frontend

A dependency-free **vanilla HTML/CSS/JS** SPA served by FastAPI at `/app` — no
build step, no `npm` at runtime. Three files: `index.html` (shell +
`marked`/`mermaid` from CDN), `styles.css` (dark design tokens), `app.js` (view
router + `fetch`/`EventSource`).

Views: **Projects → Upload → Processing (SSE) → Explorer (Markdown + Mermaid) →
Graph (SVG, colour-coded relationships) → Chat (SSE) → Health**. See
[`assets/`](../assets) for screenshots.

---

## 10. File-by-File Reference

### Entry point & config

| File | Responsibility |
|------|----------------|
| `main.py` | `create_app()` factory, lifespan (init dirs + DB), CORS, mounts static UI at `/app`, uvicorn runner |
| `app/core/config.py` | `Settings` (pydantic-settings): Gemini model/key/thinking, `data_dir`, derived `database_url` |
| `app/core/exceptions.py` | `AppError` hierarchy (400–503) + handlers → standard response shape |
| `app/core/logging.py` | JSON structured logger |

### Database

| File | Responsibility |
|------|----------------|
| `app/db/base.py` | Async engine, **sqlite-vec loader** (via `await_only` in the connect greenlet), `get_session` dependency |
| `app/db/models.py` | ORM models: Project, IngestJob, SourceDocument, OKFPage, GraphEdge, ChatMessage |
| `app/db/init.py` | `init_db()` — create dirs, `create_all`, `page_vectors` vec0 table |

### Adapters (pure parsers)

| File | Handles |
|------|---------|
| `app/adapters/base.py` | `Adapter` protocol (`matches`, `parse`) |
| `app/adapters/markdown_adapter.py` | `.md/.txt/.rst` pass-through |
| `app/adapters/markitdown_adapter.py` | PDF/DOCX/PPTX/XLSX/HTML → Markdown (MarkItDown) |
| `app/adapters/swagger_adapter.py` | OpenAPI JSON/YAML → per-path + per-schema docs; non-spec JSON/YAML fallback |
| `app/adapters/sql_adapter.py` | `CREATE TABLE` DDL → per-table docs with column extraction |
| `app/adapters/zip_adapter.py` | `is_zip` + zip-slip-safe `safe_extract` |

### Pipeline

| File | Responsibility |
|------|----------------|
| `app/pipeline/types.py` | Dataclasses: `SourceDocument`, `ProjectManifest`, `ResolvedConcept`, `ResolvedLink`, `GeneratedPage` |
| `app/pipeline/stage1_adapter.py` | Adapter dispatch + ZIP recursion |
| `app/pipeline/stage2_analyzer.py` | Heuristic manifest (langs/frameworks/services/APIs/DBs/queues, project type) |
| `app/pipeline/stage3_graph.py` | Build DiGraph, co-occurrence edges, save `graph.json` |
| `app/pipeline/stage4_extractor.py` | Per-doc Gemini structured extraction, bounded concurrency, dedup |
| `app/pipeline/stage5_linker.py` | Slugs + reference resolution + stub creation |
| `app/pipeline/stage6_generator.py` | Render OKF Markdown, write files + `index.md`, return pages |
| `app/pipeline/stage7_indexer.py` | Embed pages into `sqlite-vec` |
| `app/pipeline/orchestrator.py` | Runs stages 1–7 in its own session; per-stage job updates; graph↔page linking; health score |

### Repositories (all ORM access)

`project_repository` · `job_repository` · `source_document_repository` ·
`okf_page_repository` · `graph_edge_repository` · `chat_message_repository`.

### Services (business logic)

| File | Responsibility |
|------|----------------|
| `app/services/llm.py` | `GeminiService`: `generate_structured`, `generate_text`, `stream_text`, `embed_texts` (google-genai) |
| `app/services/embeddings.py` | `page_vectors` insert / project-scoped KNN / delete |
| `app/services/search_service.py` | BM25 + vector KNN + RRF |
| `app/services/chat_service.py` | RAG: retrieve → graph neighborhood → stream → persist |
| `app/services/graph.py` | Load/save `graph.json`, traversal helpers |
| `app/services/freshness.py` | Freshness score formula |
| `app/services/insights_service.py` | Impact analysis + onboarding |
| `app/services/health_service.py` | Documentation health metrics |
| `app/services/ingest_service.py` | Create project+job, save uploads, schedule pipeline |
| `app/services/job_stream.py` | SSE generator polling `ingest_jobs` |

### API, schemas, utils

`api/v1/` routers: `router` (aggregator), `deps`, `health`, `projects`,
`knowledge`, `graph`, `search`, `chat`, `insights`, `jobs`. Schemas:
`project`, `job`, `okf_page`, `search`, `insights`, `health`. Utils:
`response` (envelope), `pagination`, `save_file`.

---

## 11. Request Flows

**Ingestion**

```mermaid
sequenceDiagram
    participant B as Browser
    participant API as FastAPI
    participant P as Pipeline (BG task)
    participant G as Gemini
    participant DB as SQLite/FS
    B->>API: POST /projects (files)
    API->>DB: create project + job
    API-->>B: 202 {project_id, job_id}
    API->>P: BackgroundTask(run_pipeline)
    B->>API: GET /jobs/{id}/stream (SSE)
    loop stages 1..7
        P->>G: extract / embed (stages 4,7)
        P->>DB: write docs / pages / vectors + job progress
        API-->>B: progress event
    end
    P->>DB: status = complete
    API-->>B: complete event
```

**Chat (RAG over SSE)**

```mermaid
sequenceDiagram
    participant B as Browser
    participant API as FastAPI
    participant SS as SearchService
    participant GR as Graph
    participant G as Gemini
    B->>API: GET /chat/stream?q=... (SSE)
    API->>SS: hybrid search (BM25 + vec + RRF)
    API->>GR: neighborhood of retrieved slugs
    API->>G: stream answer (context + system prompt)
    loop tokens
        G-->>API: delta
        API-->>B: data: {delta}
    end
    API-->>B: data: {done, sources}
    API->>API: persist user + assistant turns
```

---

## 12. Charts & Numbers

Actual output from the **Sock Shop** demo (10 input files → knowledge base):

```mermaid
pie showData title OKF pages by type (31 total)
    "glossary" : 13
    "api" : 7
    "service" : 6
    "database" : 3
    "architecture" : 1
    "worker" : 1
```

| Metric | Value |
|--------|------:|
| Input files | 10 |
| OKF pages generated | 31 |
| Graph nodes / edges | 17 / 49 |
| Embedding dimensions | 1536 |
| Health score | 0.59 |
| LLM calls (extraction) | ~10 |

Relationship vocabulary in the graph: `CALLS`, `READS_FROM`, `PUBLISHES_TO`,
`USES`, `EXPOSES`.

---

## 13. Design Decisions & Trade-offs

| Decision | Why | Trade-off / Phase-2 fix |
|----------|-----|--------------------------|
| SQLite + sqlite‑vec | single file, zero ops, embedded KNN [[10]](#ref-10) | single-writer; → Postgres + pgvector |
| NetworkX + `graph.json` | in-memory, serializable, no server | not queryable at scale; → Neo4j/FalkorDB |
| BM25 rebuilt per query | pure-Python, no index to maintain [[9]](#ref-9) | O(corpus) per query; → persistent index (Tantivy) |
| `BackgroundTasks` | no broker for POC | no retries/distribution; → Celery + Redis |
| Heuristic Stage 2–3 (no LLM) | deterministic, no hallucination | shallow relationships; → LLM-assisted edges |
| Co-occurrence edges | simple, explainable | dense on overview docs; → scoped/weighted edges |
| One Gemini model everywhere | cost/latency simplicity | → Flash (extract) + Pro (synthesis) split |
| Gemini structured output | schema-validated concepts [[8]](#ref-8) | provider-specific; wrapped in `GeminiService` |

---

## 14. Related Work, Papers & Articles

- **RAG** — Lewis et al., *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*, NeurIPS 2020. The foundational retrieve-then-generate pattern this project's chat builds on [[4]](#ref-4).
- **Reciprocal Rank Fusion** — Cormack, Clarke & Büttcher, SIGIR 2009. The fusion algorithm used for hybrid search [[5]](#ref-5).
- **BM25** — Robertson & Zaragoza, *The Probabilistic Relevance Framework: BM25 and Beyond*, 2009. The sparse ranker [[6]](#ref-6).
- **GraphRAG** — Microsoft Research, 2024. Motivates the graph-neighborhood context in chat; reports large gains from graph-structured retrieval over private text [[7]](#ref-7).
- **OKF** — Google Cloud, *Open Knowledge Format*, June 2026. The output format and philosophical anchor [[1]](#ref-1)[[3]](#ref-3).
- **sqlite-vec** — Alex Garcia (Mozilla Builders), 2024. Local, embedded vector search [[10]](#ref-10).
- **MarkItDown** — Microsoft, 2024. Any-document-to-Markdown for LLMs [[11]](#ref-11).
- **Sock Shop** — Weaveworks, cloud-native reference microservices used as the demo corpus [[12]](#ref-12).

---

## 15. Future Improvements & Scale

**Correctness / quality**
- LLM-assisted (or embedding-similarity) edge inference to replace naive co-occurrence; weight and prune edges.
- LLM-judged `description_quality` for freshness (currently a length heuristic).
- Incremental re-ingestion (diff a re-uploaded file, regenerate only affected pages).
- Deduplicate concepts across documents semantically, not just by `(type, title)`.

**Retrieval**
- Persistent BM25 index (Tantivy) instead of per-query rebuild.
- Cross-encoder re-ranking after RRF; query expansion / RAG-Fusion.
- Full GraphRAG-style community summaries for global ("what is this system?") questions [[7]](#ref-7).

**Scale & ops (the Phase-2 upgrade path)**

```mermaid
flowchart LR
    subgraph POC
        A1[SQLite + sqlite-vec]
        A2[NetworkX + graph.json]
        A3[BackgroundTasks]
        A4[Local filesystem]
        A5[One Gemini model]
    end
    subgraph Production
        B1[Postgres + pgvector]
        B2[Neo4j / FalkorDB]
        B3[Celery + Redis]
        B4[S3 / MinIO]
        B5[Flash extract + Pro synth]
    end
    A1-->B1
    A2-->B2
    A3-->B3
    A4-->B4
    A5-->B5
```

- **Multi-tenant & auth**: per-org isolation, ACLs, API keys.
- **Live sources**: Notion / Confluence / GitHub adapters for continuous sync instead of manual upload.
- **Observability**: Prometheus + tracing around pipeline stages and LLM calls; token/cost accounting.
- **Horizontal scale**: stateless API replicas behind a queue; object storage for bundles; managed vector DB.

---

## 16. References

<a id="ref-1"></a>[1] Google Cloud Blog — *How the Open Knowledge Format can improve data sharing.* https://cloud.google.com/blog/products/data-analytics/how-the-open-knowledge-format-can-improve-data-sharing

<a id="ref-2"></a>[2] GoogleCloudPlatform/knowledge-catalog — *OKF SPEC.md.* https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md

<a id="ref-3"></a>[3] MarkTechPost — *Google Cloud Introduces Open Knowledge Format (OKF).* https://www.marktechpost.com/2026/06/16/google-cloud-introduces-open-knowledge-format-okf-a-vendor-neutral-markdown-spec-for-giving-ai-agents-curated-context/

<a id="ref-4"></a>[4] Lewis et al. — *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*, NeurIPS 2020. https://arxiv.org/abs/2005.11401

<a id="ref-5"></a>[5] Cormack, Clarke & Büttcher — *Reciprocal Rank Fusion outperforms Condorcet and individual rank learning methods*, SIGIR 2009. https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf

<a id="ref-6"></a>[6] Robertson & Zaragoza — *The Probabilistic Relevance Framework: BM25 and Beyond*, 2009. https://www.staff.city.ac.uk/~sbrp622/papers/foundations_bm25_review.pdf

<a id="ref-7"></a>[7] Microsoft Research — *GraphRAG: Unlocking LLM discovery on narrative private data.* https://www.microsoft.com/en-us/research/blog/graphrag-unlocking-llm-discovery-on-narrative-private-data/

<a id="ref-8"></a>[8] Google — *Gemini API: structured output & the `google-genai` SDK.* https://ai.google.dev/gemini-api/docs/structured-output

<a id="ref-9"></a>[9] `rank_bm25` — Okapi BM25 in Python. https://github.com/dorianbrown/rank_bm25

<a id="ref-10"></a>[10] Alex Garcia — *Introducing sqlite-vec v0.1.0.* https://alexgarcia.xyz/blog/2024/sqlite-vec-stable-release/index.html · repo: https://github.com/asg017/sqlite-vec

<a id="ref-11"></a>[11] Microsoft — *MarkItDown.* https://github.com/microsoft/markitdown

<a id="ref-12"></a>[12] Weaveworks — *Sock Shop microservices demo.* https://github.com/microservices-demo/microservices-demo

<a id="ref-13"></a>[13] NetworkX. https://networkx.org · FastAPI. https://fastapi.tiangolo.com · Pydantic. https://docs.pydantic.dev
