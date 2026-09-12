"""MCP layer (Spec S8): exposes generate_sql / describe_schema / run_query as MCP 2.0 tools.

MCP 2.0 (revision 2026-07-28): stateless, mcp.server.mcpserver.MCPServer, transport
streamable-http. Same SQLAssistant instances as the FastAPI layer (S9) — the guard runs
on every path, including run_query (S5).
"""
from mcp.server.mcpserver import MCPServer

from .assistant import SQLAssistant
from .backends import get_backend
from .config import load_config


def build_mcp_server(config_path: str = "config.yaml",
                      backend_overrides: dict | None = None,
                      client_overrides: dict | None = None) -> MCPServer:
    cfg = load_config(config_path)
    assistants: dict[str, SQLAssistant] = {}
    for name, dc in cfg.databases.items():
        backend = (backend_overrides or {}).get(name) or get_backend(dc)
        assistants[name] = SQLAssistant(cfg.llm, backend, cfg.security, default_schema=dc.schema_)
    for name, client in (client_overrides or {}).items():
        assistants[name].client = client  # Tests: Fake-LLM injizieren

    mcp = MCPServer("sql-assistant", version="1.0.0")

    @mcp.tool()
    def generate_sql(prompt: str, database: str) -> str:
        """Generiert ein read-only SQL-Statement (SELECT/WITH) für die genannte Datenbank.
        Führt NICHT aus. Nutzt Schema-Introspection, um echte Tabellen/Spalten zu verwenden."""
        if database not in assistants:
            return f"Fehler: unbekannte Datenbank {database}"
        return assistants[database].generate(prompt)["query"]

    @mcp.tool()
    def describe_schema(database: str) -> str:
        """Listet alle Schemas und ihre Basistabellen der Datenbank auf (Metadaten, kein LLM)."""
        if database not in assistants:
            return f"Fehler: unbekannte Datenbank {database}"
        a = assistants[database]
        return "\n".join(f"{s}: {', '.join(a.backend.list_tables(s))}" for s in a.backend.list_schemas())

    @mcp.tool()
    def run_query(database: str, sql: str) -> str:
        """Führt SQL aus - NUR nach Guard-Prüfung. Nur SELECT/WITH erlaubt (DML/DDL werden abgewiesen)."""
        if database not in assistants:
            return f"Fehler: unbekannte Datenbank {database}"
        result = assistants[database].run_manual(sql)
        if "error" in result:
            return f"ABGELEHNT: {result['error']}"
        return f"Zeilen: {len(result['rows'])}{' (gekürzt)' if result['truncated'] else ''}\n{result['rows']}"

    return mcp


if __name__ == "__main__":
    build_mcp_server().run(transport="streamable-http", host="127.0.0.1", port=8765)