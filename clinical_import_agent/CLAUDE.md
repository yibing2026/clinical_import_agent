# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Tech stack

| Layer | Technology |
|-------|-----------|
| API | FastAPI (0.110+), Uvicorn, python-multipart, websockets |
| Agent | LangGraph 0.2+, LangChain 0.3+, LangChain-Anthropic |
| LLM | Anthropic Claude (default), OpenAI GPT, or local OpenAI-compatible API |
| RAG | ChromaDB 0.5+ (embedded, all-MiniLM-L6-v2) |
| Database | PostgreSQL via SQLAlchemy 2.0+ (async), asyncpg, Alembic |
| Cache | Redis 5.0+ (opportunistic — degrades gracefully if absent) |
| ETL | Pandas 2.2+, NumPy, openpyxl, xlrd, pdfplumber |
| Validation | Pydantic 2.7+, pydantic-settings |
| Frontend | Plain HTML/CSS/JS (no framework, no npm, single file `static/upload.html`) |
| Python | 3.11+ |

## Commands

```bash
# Start dev server (hot-reload, from clinical_import_agent/):
python start.py

# Or directly from src/:
cd src && uvicorn clinical_import_agent.main:app --reload --host 0.0.0.0 --port 8000

# Run all tests:
pytest tests/

# Run single test file:
pytest tests/test_ast_validator.py

# DB migrations (from clinical_import_agent/):
alembic upgrade head
alembic revision --autogenerate -m "description"

# Install with dev deps:
pip install -e ".[dev]"
```

**Startup dependencies** — PostgreSQL and Redis must be running first. ChromaDB is embedded (no separate process). `.env` must exist at `clinical_import_agent/.env` (copy from `.env.example`).

## Directory structure

```
clinical_import_agent/          # Project root (git root)
├── .env                        # LLM keys, DB URL, app config (required)
├── .env.example                # Template — copy to .env
├── pyproject.toml              # Dependencies, build config
├── alembic/                    # DB migrations
│   └── versions/
├── src/
│   └── clinical_import_agent/  # Python package root
│       ├── main.py             # FastAPI app factory + top-level routes
│       ├── config.py           # pydantic-settings (reads .env)
│       ├── start.py            # Convenience launcher
│       ├── api/                # Route handlers
│       ├── services/           # Business logic (15 services)
│       ├── security/           # AST validator + sandbox
│       ├── db/                 # SQLAlchemy models, session, Redis helpers
│       ├── models/             # Pydantic schemas, enums
│       ├── utils/              # Logging, token counter, file_utils, id_utils
│       └── static/             # upload.html (single-page frontend)
├── tests/                      # pytest tests
├── uploads/                    # Uploaded files (runtime)
├── program_cache/              # Fingerprint-cached mapping plans (runtime)
└── chroma_db/                  # ChromaDB persistence (runtime)
```

## Naming conventions

- **Python files**: `snake_case` — `inventory_service.py`, `langgraph_agent.py`
- **Classes**: `PascalCase` — `InventoryService`, `PrivacyService`, `ConversationalAgent`
- **Functions/methods**: `snake_case` — `build_field_inventory()`, `_inventory_one_file()`
- **Private module-level**: single underscore — `_tasks`, `_update_task()`, `_SAFE_BUILTINS`
- **Constants**: `UPPER_SNAKE_CASE` — `_TASK_TTL`, `_EXPECTED_COLUMNS`, `_NULL_MARKERS`
- **APIs**: REST prefix `/api/v1/`, WebSocket at `/api/v1/chat/ws/{id}`, HTML routes bare (`/`, `/chat`)
- **Logger names**: `get_logger(__name__)` always (auto-prefixes `clinical_import_agent.`)
- **Docstrings**: Chinese for end-user facing messages, English for internal routing/state docs
- **Type hints**: Use `from __future__ import annotations`, `Optional[X]` → `X | None`, all public methods typed

## Files NOT to modify

- `.env` and `.env.example` — API keys, do not commit real values
- `alembic/versions/*.py` — managed by Alembic auto-generation
- `program_cache/*.json` — auto-generated fingerprints, deleted only for cache invalidation
- `chroma_db/` — ChromaDB internal storage, never edit manually
- `uploads/` — runtime uploads, do not touch
- `clinical_import_agent/main.py` — app factory structure is stable, only change route registrations
- `clinical_import_agent/config.py` — pydantic-settings, only add new settings with matching `.env.example` entries

## Pre-commit checklist

Before committing, verify:

1. **Tests pass** — `pytest tests/` (no failures)
2. **Server starts** — `uvicorn clinical_import_agent.main:app` boots without import errors
3. **No hardcoded credentials** — grep for `sk-`, `password`, `secret` outside `.env`/`.env.example`
4. **`.env` and `.env.example` are in sync** — every key in `.env.example` has a corresponding entry in `.env` with a real or placeholder value
5. **No new `datetime.utcnow()`** — use `datetime.now(timezone.utc)` everywhere
6. **No `pd.to_datetime()` without `format="mixed"`** — pandas 2.2+ requirement
7. **New settings** — if you add a `Field(alias=...)` to `config.py`, add the same `ALIAS=value` to `.env.example`
8. **`_SAFE_BUILTINS` in sync with LLM prompt** — if you add/remove a sandbox helper, update `llm_service.py` `_SYSTEM_PROMPT` so generated code doesn't reference undefined names

## Architecture

5-layer design for importing heterogeneous clinical data into PostgreSQL via an LLM-driven agent:

1. **UI** — `static/upload.html` with two tabs: 5-step form wizard + WebSocket chat. Pure HTML/CSS/JS.
2. **API** — `main.py` → `api/router.py` (`/api/v1`) → `upload.py`, `tasks.py`, `chat.py`, `export.py`. REST + WebSocket.
3. **Agent** — `langgraph_agent.py` (7-tool StateGraph for import pipeline) + `conversation_agent.py` (WebSocket chat with LLM thinking → action execution). Both share `llm_service.py`.
4. **Security** — `ast_validator.py` (AST whitelist) + `sandbox.py` (restricted `exec(code, ns, ns)`, curated builtins + helpers `clean_value`, `safe_float`, `safe_int`).
5. **Data** — PostgreSQL (14 clinical tables + 3 audit tables), Redis (TTL 1h, degrades gracefully), ChromaDB (embedded, semantic similarity for mapping reuse).

**Data flow**: Upload → `_run_pipeline()` → LangGraph agent tool loop → hardcoded fallback (parse→inventory→mapping LLM→transform sandbox→privacy→quality) → `dry_run_ready` → user confirms → write DB → export ZIP.

## Key details

- **Task store is ephemeral** — `_tasks: dict` lives in memory. Hot-reload clears it. `_tables` (DataFrames) lost on restart → UI says "re-run pipeline". Background tasks guard with `if task_id not in _tasks: return`.
- **Two `.env` files** — `clinical_import_agent/.env` (used by `start.py`) and `src/.env` (when running from `src/`). Keep them identical.
- **Chat is non-streaming on purpose** — streaming (`stream=True`) with the OpenAI proxy API caused hard-to-debug hangs. `_call_llm_for_thinking()` uses plain `stream=False` with 60s timeout. Demo fallback when no API key.
- **ChromaDB depends on CWD** — default path `./chroma_db`. Running from different directories creates separate (empty) collections.
- **AST validator double-reports** — `visit_Call` and `visit_Attribute` both flag the same forbidden call (cosmetic, not fixed).
- **`_update_task` skips silently** — if task not in `_tasks`, logs warning and returns (survives worker restart).

## Common pitfalls

- Changing `.env` requires manual restart (uvicorn `--reload` doesn't watch parent directory).
- `_tasks[task_id]` direct access will KeyError after reload — always use `_tasks.get(task_id, {})`.
- ChromaDB `n_results` must be ≥ 1 — guard with `if total == 0: return []`.
- LLM system prompt (`_SYSTEM_PROMPT` in `llm_service.py`) must list ALL sandbox helpers to prevent `NameError` in generated code.
