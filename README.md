# sql-assistant

Natural-language SQL generation and guarded execution for **PostgreSQL, MySQL, Oracle and
Snowflake**, exposed as a **FastAPI** service and an **MCP 2.0** server. The LLM backend
(model, base URL, API key) is fully user-configured — no built-in defaults, no vendor lock-in.

| | |
|---|---|
| Status | Alpha (0.1.0) |
| Language | Python 3.12, managed with uv |
| License | MIT |
| CI-relevant tests | 63 (unit + integration fakes + live MCP smoke) |

## Why

LLM-generated SQL against production databases fails in predictable ways: invented table
names, wrong dialect, and mutating statements hidden in seemingly innocent queries.
`sql-assistant` addresses each failure mode structurally rather than by prompt engineering:

1. **Schema introspection first** — before the LLM sees the prompt, real table and column
   metadata is queried from the target database and injected into the context. The model
   can only reference objects that exist.
2. **Regex guard before execution** — every statement, generated or manual, passes a
   whitelist/blacklist filter. Rejected statements never reach the database driver.
3. **Read-only execution** — connections are opened read-only at the driver level, with a
   row cap on every query.

## Architecture

```
config.yaml ──► AppConfig (pydantic)
                    │
                    ├── LLMConfig ─────► OpenAI-compatible client (model/base_url/api_key)
                    ├── DatabaseConfig ─► Backend factory (postgres/mysql/oracle/snowflake)
                    └── SecurityConfig ─► Guard parameters + max_rows
                                        │
              ┌─────────────────────────┴────────────────────────┐
              │              SQLAssistant (core)                  │
              │  introspect ─► prompt ─► LLM ─► guard ─► execute  │
              └────────────────┬──────────────────┬───────────────┘
                               │                  │
                        FastAPI (api.py)    MCP server (mcp_server.py)
```

Both frontends share the same `SQLAssistant` instances — security logic exists exactly once
and cannot be bypassed by choosing the other protocol.

```
src/sql_assistant/
├── config.py            # pydantic models, YAML loader
├── llm.py               # OpenAI-compatible client from user config
├── guard.py             # SQL whitelist/blacklist filter
├── introspect.py        # schema context builder (keyword match, caps)
├── assistant.py         # orchestration: introspect → prompt → LLM → guard → execute
├── api.py               # FastAPI layer
├── mcp_server.py        # MCP 2.0 layer (streamable-http)
└── backends/
    ├── base.py          # Backend interface + row-cap logic
    ├── postgres.py      # psycopg2, session readonly
    ├── mysql.py         # mysql-connector, session read only
    ├── oracle.py        # oracledb thin mode, transaction read only
    └── snowflake.py     # snowflake-connector, role-based
```

## Security model

| Ring | Mechanism | Implementation |
|---|---|---|
| 1 | Metadata before generation | `introspect.py` builds context from live `list_schemas` / `list_tables` / `describe_table` calls; keyword match selects the schema, hard caps on tables (20) and context size (8000 chars) |
| 2 | Regex guard | First keyword must be `SELECT` or `WITH` (whitelist); 25 forbidden keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `TRUNCATE`, `GRANT`, `EXEC`, …) matched on word boundaries against the statement with string literals stripped; single statement only, semicolons rejected |
| 3 | Read-only execution | psycopg2 `set_session(readonly=True)`; MySQL `SET SESSION TRANSACTION READ ONLY`; Oracle `SET TRANSACTION READ ONLY`; Snowflake via read-only role; row cap `max_rows` enforced in the base adapter |

The guard is configuration-driven: `security.allow_ddl: true` additionally whitelists
`CREATE`/`ALTER`/`DROP` for migration-style workflows. DML is never allowed.

**Still the operator's responsibility:** run the service against accounts with read-only
privileges, keep `config.yaml` out of version control, and prefer least-privilege roles.
The regex guard is a second line of defense, not a substitute for database permissions.

## Installation

```bash
git clone https://github.com/FBR65/sql-assistant.git
cd sql-assistant
uv sync
cp sample.config.yaml config.yaml   # then fill in real values
```

## Configuration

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
    user: ro_user                     # use a read-only account
    password: geheim
    database: analytics
    schema: public

security:
  allow_ddl: false                    # true additionally allows CREATE/ALTER/DROP
  max_rows: 1000
```

All four backend types are supported; see `sample.config.yaml` for complete examples
(Oracle uses easy-connect DSN, Snowflake uses account/warehouse/role).

## Usage

**FastAPI:**

```bash
uv run uvicorn sql_assistant.api:create_app --factory --host 0.0.0.0 --port 8000
```

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Service status + configured backends |
| POST | `/api/query` | `{prompt, database, execute}` → SQL text, optionally executed rows |
| GET | `/api/databases/{name}/metadata` | Schemas and tables |
| GET | `/api/databases/{name}/tables/{table}?schema=` | Column metadata |

```bash
curl -X POST localhost:8000/api/query \
  -H 'Content-Type: application/json' \
  -d '{"prompt": "Top 10 customers by revenue", "database": "pg_main", "execute": true}'
```

**MCP server** (protocol revision 2026-07-28, streamable-http):

```bash
uv run python -m sql_assistant.mcp_server     # serves http://127.0.0.1:8765/mcp
```

| Tool | Purpose |
|---|---|
| `generate_sql(prompt, database)` | Generates read-only SQL, no execution |
| `describe_schema(database)` | Lists schemas and tables (no LLM involved) |
| `run_query(database, sql)` | Executes after guard; SELECT/WITH only |

## Tests

```bash
uv run pytest -q        # 63 passed
```

| Suite | Coverage |
|---|---|
| `test_config.py` | YAML loading, defaults, validation |
| `test_llm.py` | Config values reach the API call unchanged (spied client) |
| `test_backends.py` | Row cap, metadata mapping, read-only flags (fake connections) |
| `test_guard.py` | 33 attack and edge cases, incl. DML hidden in CTE and multi-statement injection |
| `test_introspect.py` | Schema keyword match, fallback, table/char caps |
| `test_assistant.py` | Guard ordering: rejected statements never reach the fake backend |
| `test_api.py` | All endpoints over HTTP, guard rejection via API |
| `test_mcp.py` | Tool registration, guard rejection, generation, schema listing |

External systems are always faked; no test requires a live database or LLM endpoint.

## Limitations

- Oracle/Snowflake metadata queries assume standard catalogs (`ALL_TAB_COLUMNS`,
  `INFORMATION_SCHEMA`); heavily restricted accounts may need catalog adjustments.
- The guard is lexical: comments obfuscation and exotic unicode tricks are not fully covered;
  driver-level read-only mode is the authoritative layer.
- No connection pooling yet — one connection per backend instance.