"""FastAPI layer (Spec S7): exposes the SQLAssistant core over HTTP.

Endpoints:
  GET  /api/health
  POST /api/query                      (prompt, database, execute)
  GET  /api/databases/{name}/metadata  (schemas + tables)
  GET  /api/databases/{name}/tables/{table}
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .assistant import SQLAssistant
from .backends import get_backend
from .config import AppConfig, load_config

_DIALECTS = {
    "postgres": "PostgreSQL",
    "mysql": "MySQL",
    "oracle": "Oracle Database (Oracle SQL dialect)",
    "snowflake": "Snowflake SQL",
}


class QueryRequest(BaseModel):
    prompt: str
    database: str
    execute: bool = True


class QueryResponse(BaseModel):
    query: str | None = None
    response_text: str | None = None
    rows: list[dict] | None = None
    truncated: bool | None = None
    error: str | None = None


def create_app(config_path: str = "config.yaml", config: AppConfig | None = None,
               backend_overrides: dict[str, object] | None = None) -> FastAPI:
    """App factory. Accepts a pre-built AppConfig for testing; otherwise loads from file.

    backend_overrides: {database_name: Backend} ersetzt die konfigurierten Backends
    (Tests injizieren hier Fakes, ohne echte Verbindungen zu bauen).
    """
    cfg = config or load_config(config_path)
    assistants: dict[str, SQLAssistant] = {}
    for name, dc in cfg.databases.items():
        backend = (backend_overrides or {}).get(name) or get_backend(dc)
        assistants[name] = SQLAssistant(cfg.llm, backend, cfg.security, default_schema=dc.schema_)
    # Für Tests: LLM-Clients austauschbar machen
    app = FastAPI(title="SQL-Assistant", version="0.1.0")
    app.state.assistants = assistants

    def _assistant(name: str) -> SQLAssistant:
        a = assistants.get(name)
        if a is None:
            raise HTTPException(404, f"unbekannte Datenbank: {name}")
        return a

    @app.get("/api/health")
    def health():
        return {"status": "ok", "backends": list(assistants)}

    @app.post("/api/query", response_model=QueryResponse)
    def query(req: QueryRequest):
        a = _assistant(req.database)
        dialect = _DIALECTS.get(cfg.databases[req.database].type, "SQL")
        try:
            if req.execute:
                return a.execute(req.prompt, dialect_hint=dialect)
            return a.generate(req.prompt, dialect_hint=dialect)
        except HTTPException:
            raise
        except Exception as e:  # DB-Fehler sauber an den Client
            raise HTTPException(502, f"Datenbankfehler: {e}") from e

    @app.get("/api/databases/{name}/metadata")
    def metadata(name: str):
        a = _assistant(name)
        return {s: a.backend.list_tables(s) for s in a.backend.list_schemas()}

    @app.get("/api/databases/{name}/tables/{table}")
    def table(name: str, table: str, schema: str | None = None):
        a = _assistant(name)
        return a.backend.describe_table(schema or a.default_schema or "public", table)

    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(create_app(), host="127.0.0.1", port=8000)