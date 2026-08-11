# Clinical Import Agent — Architecture

```
                        🏥 Clinical Import Agent
              Multi-Center Hospital Clinical Data Auto-Import
                                (deterministic pipeline)
```

## Architected layers

```
┌──────────────────────────────────────────────────────────┐
│  FRONTEND  static/upload.html (single-page, two tabs)    │
│            Tab 1: 5-step wizard (REST polling)           │
│            Tab 2: WebSocket chat (conversational agent)  │
└──────────────────────┬───────────────────────────────────┘
                       │ REST + FormData  /  WebSocket
┌──────────────────────▼───────────────────────────────────┐
│  API LAYER  api/ (FastAPI + Uvicorn)                     │
│  /api/v1/tasks/upload  →  trigger deterministic pipeline │
│  /api/v1/tasks/{id}    →  poll status via _get_task_or_load│
│  /api/v1/tasks/{id}/dry-run  →  render table previews    │
│  /api/v1/tasks/{id}/import   →  write to PostgreSQL      │
│  /api/v1/chat/*             →  conversational agent (WS) │
└──────────────────────┬───────────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────────┐
│  PIPELINE  (services/ — ONE deterministic path)          │
│                                                          │
│  FileService ──► ParserService ──► InventoryService      │
│       │                                    │             │
│       │  fingerprint cache (SHA-256)       │             │
│       │  RAG cache (ChromaDB cosine)       │             │
│       │         ┌──────────────────────────┘             │
│       │         ▼                                        │
│       │  MappingService ──► LLM (one call + retry)       │
│       │         │                                        │
│       │         ▼                                        │
│       │  TransformService ──► AST Validator + Sandbox    │
│       │         ▼                                        │
│       │  PrivacyService ──► PII drop + pseudonymize      │
│       │         ▼                                        │
│       │  QualityService ──► 10 checks + auto-fix         │
│       │         ▼                                        │
│       │  DBService ──► PostgreSQL (14 clinical tables)   │
│       │         ▼                                        │
│       │  ExportService ──► ZIP (CSV + mapping + JSONL)   │
└──────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────┐
│  SECURITY (security/)                                     │
│                                                          │
│  Layer 1: AST Validator                                  │
│    ✗ import/from, exec/eval, open, os, sys, subprocess   │
│    ✗ dunder methods, dangerous attribute chains          │
│    ✗ 30+ forbidden items — failure → feedback to LLM     │
│                                                          │
│  Layer 2: Sandbox (restricted exec)                      │
│    ns = {pd, np, math, statistics, datetime, json}       │
│         + 50 safe builtins (no open/eval/__import__)     │
│         + helpers: clean_value, safe_float, safe_int     │
│    exec(code, ns, ns) — shared namespace for closures    │
└──────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────┐
│  DATA (db/ + models/)                                     │
│                                                          │
│  PostgreSQL (asyncpg + SQLAlchemy 2.0)                   │
│    10 clinical tables: patient, encounter, sample,       │
│      lab_item, culture_item, imaging_item,               │
│      pathogen_detection, quality_evidence,               │
│      clinical_context, interpretation                    │
│    Audit: mapping_review, import_issue                   │
│    Agent persistence: task_record, conversation_*,       │
│      conversation_summary                                │
│    pool_recycle=3600, pool_pre_ping=True                 │
│                                                          │
│  Redis (optional, degrades gracefully)                   │
│    Hot task cache: task:{id}, TTL 1h                     │
│    Session cache: session:{id}, TTL 1h                   │
│                                                          │
│  ChromaDB (embedded, all-MiniLM-L6-v2)                   │
│    Semantic search for historical mapping plans          │
│    Complement to SHA-256 fingerprint exact cache         │
│                                                          │
│  Alembic (migrations)                                    │
│    alembic/versions/001_initial_schema.py                │
│    config sources DATABASE_URL from app settings          │
│    async engine with poolclass=NullPool                  │
└──────────────────────────────────────────────────────────┘
```

## Data flow (one import task)

```
User upload → _run_pipeline()
  │
  ├─ Store files → extract archives
  ├─ Parse (xlsx/csv/pdf → DataFrames)
  ├─ Field inventory (types, semantics, privacy risk)
  │
  ├─ Mapping (LLM with retry):
  │   ├─ L0: SHA-256 fingerprint → HIT? return cached
  │   ├─ L1: ChromaDB search → few-shot into LLM prompt
  │   └─ LLM generate → AST validate → on failure feed error back
  │       Retry: exponential backoff (base * 2^attempt)
  │
  ├─ Transform: execute LLM code in sandbox → dict[str, DataFrame]
  ├─ Privacy: drop PII columns, pseudonymize quasi-identifiers
  ├─ Quality: 10 checks + whitelist auto-fix
  │
  ├─ dry_run_ready → user reviews preview (polled via REST)
  ├─ User confirms import → write to PostgreSQL → export ZIP
  └─ completed
```

## LLM's role (strict boundary)

```
LLM is called ONCE per task — to generate the mapping plan + transformation program.
It does NOT control execution flow or decide pipeline step order.
The pipeline routing is hardcoded in upload.py::_run_deterministic_pipeline.

LLM does:                         System does:
  analyze field inventory           parse files
  produce MappingPlan JSON          build field inventory
  write transformation code         AST validate + sandbox execute
  fix code on validation failure    privacy protection
  (no execution control)            quality checks + auto-fix
                                    write to database
```

## Task state

```
_tasks: dict[uuid.UUID, dict]   ← in-memory primary
  ├─ Redis fire-and-forget      ← hot cache (best-effort)
  └─ PG task_record JSONB       ← durable (async persist)

_get_task_or_load(task_id):
  1. Check _tasks dict
  2. Try Redis (get_cached_task)
  3. Try PostgreSQL (TaskRecord)
  4. Return 404

_update_task(task_id, **kw):
  1. Update _tasks dict (skip if missing — hot-reload guard)
  2. Fire-and-forget to Redis + PG

Note: _tables (DataFrame dicts) are NOT persisted.
Service restart → re-run pipeline to get dry-run preview.
```

## Directory structure

```
clinical_import_agent/
├── start.py                  ← entry: python start.py
├── .env / .env.example       ← config (LLM keys, DB URL, etc.)
├── pyproject.toml            ← dependencies
├── alembic/                  ← DB migrations
│   └── versions/
├── src/clinical_import_agent/
│   ├── main.py               ← FastAPI app factory + lifespan
│   ├── config.py             ← pydantic-settings + startup validation
│   ├── api/
│   │   ├── router.py         ← /api/v1 mount
│   │   ├── upload.py         ← upload + deterministic pipeline
│   │   ├── tasks.py          ← status, dry-run, import confirmation
│   │   ├── chat.py           ← WebSocket + REST chat
│   │   └── export.py         ← download + program cache
│   ├── services/
│   │   ├── llm_service.py         ← unified LLM adapter
│   │   ├── mapping_service.py     ← mapping generation + retry + cache
│   │   ├── mapping_rag_service.py ← ChromaDB semantic search
│   │   ├── fingerprint_service.py ← SHA-256 exact cache
│   │   ├── langgraph_agent.py     ← LangGraph agent (reserved, not in main path)
│   │   ├── conversation_agent.py  ← WebSocket conversational agent
│   │   ├── file_service.py        ← file storage & extraction
│   │   ├── parser_service.py      ← xlsx/csv/pdf parsing
│   │   ├── inventory_service.py   ← field inventory builder
│   │   ├── transform_service.py   ← sandbox execution
│   │   ├── privacy_service.py     ← PII detection & pseudonymization
│   │   ├── quality_service.py     ← 10 quality checks + auto-fix
│   │   ├── db_service.py          ← schema + batch INSERT
│   │   └── export_service.py      ← ZIP packaging
│   ├── security/
│   │   ├── ast_validator.py       ← AST whitelist (30+ forbidden items)
│   │   └── sandbox.py             ← restricted exec() environment
│   ├── db/
│   │   ├── base.py, session.py    ← async engine + session
│   │   ├── models.py              ← 14 ORM models
│   │   └── redis.py               ← Redis helpers (graceful degradation)
│   ├── models/
│   │   ├── schemas.py             ← Pydantic models
│   │   └── enums.py               ← enum definitions
│   ├── utils/
│   │   ├── token_counter.py       ← tiktoken + fallback
│   │   ├── logging.py             ← structured logging
│   │   ├── file_utils.py          ← magic-byte format detection
│   │   └── id_utils.py            ← ID generation + hashing
│   └── static/
│       └── upload.html            ← single-page UI (form + chat tabs)
└── tests/
    ├── conftest.py
    ├── test_ast_validator.py
    ├── test_parser_service.py
    ├── test_privacy_service.py
    ├── test_mngs_demo.py
    └── test_integration_dry_run.py
```
