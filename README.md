# SQL-Assistant

Natural-language SQL generation + guarded execution for **PostgreSQL, MySQL, Oracle, Snowflake**.
Exposed as **FastAPI** service and **MCP 2.0** server. The LLM (model, base_url, api_key) is fully
user-configured — no built-in defaults.

## Security model (three rings)

1. **Schema introspection first** — before the LLM sees the prompt, real table/column metadata
   is pulled from the database and injected into the context. No invented tables.
2. **Regex guard** — every statement (generated or manual) passes a whitelist/blacklist filter
   before reaching the database: SELECT/WITH only, 25 forbidden keywords, single statement,
   string literals stripped before keyword matching.
3. **Read-only execution** — connections opened readonly at driver level
   (psycopg2 `set_session(readonly=True)`, MySQL `SET SESSION TRANSACTION READ ONLY`,
   Oracle `SET TRANSACTION READ ONLY`, Snowflake via role privileges) plus `max_rows` cap.

## Installation

```bash
git clone <this-repo> && cd sql-assistant
uv sync
cp sample.config.yaml config.yaml   # dann Werte eintragen
```

## Configuration (`config.yaml`)

```yaml
llm:
  model: deepseek-v4-flash:0731       # any model behind base_url
  base_url: https://ollama.com/v1     # OpenAI-compatible endpoint
  api_key: ${SQLASSISTANT_API_KEY}    # or literal key
  temperature: 0.0
  max_tokens: 2048

databases:
  pg_main:
    type: postgres                    # postgres | mysql | oracle | snowflake
    host: pg.example.internal
    port: 5432
    user: ro_user
    password: geheim
    database: analytics
    schema: public

security:
  allow_ddl: false                    # true additionally allows CREATE/ALTER/DROP
  max_rows: 1000
```

## Run

**FastAPI:**
```bash
uv run uvicorn sql_assistant.api:create_app --factory --host 0.0.0.0 --port 8000
# Swagger: http://localhost:8000/docs
```

**MCP server (streamable-http):**
```bash
uv run python -m sql_assistant.mcp_server     # serves http://127.0.0.1:8765/mcp
```

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Service + backend list |
| POST | `/api/query` | `{prompt, database, execute}` → SQL (and optionally executed rows) |
| GET | `/api/databases/{name}/metadata` | Schemas + tables |
| GET | `/api/databases/{name}/tables/{table}?schema=` | Column metadata |

## MCP tools

| Tool | Purpose |
|---|---|
| `generate_sql(prompt, database)` | Generates read-only SQL (no execution) |
| `describe_schema(database)` | Lists schemas + tables |
| `run_query(database, sql)` | Executes after guard — SELECT/WITH only |

## Tests

```bash
uv run pytest -q      # 30+ tests: config, LLM client, backends, guard, introspection, API, MCP
```

## Architektur

```
config.yaml ──► AppConfig (pydantic)
                    │
                    ├── LLMConfig ──► OpenAI client (base_url + api_key + model from config)
                    ├── DatabaseConfig ──► Backend factory (postgres/mysql/oracle/snowflake)
                    └── SecurityConfig ──► Guard + max_rows
                                        │
              ┌─────────────────────────┴────────────────────────┐
              │              SQLAssistant (S9)                    │
              │  introspect ─► prompt ─► LLM ─► guard ─► execute  │
              └────────────────┬──────────────────┬───────────────┘
                               │                  │
                        FastAPI (api.py)    MCP server (mcp_server.py)
```