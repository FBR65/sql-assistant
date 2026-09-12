"""MCP-Tests (Spec S8) ohne laufenden HTTP-Server: Tools direkt über _tool_manager aufrufen."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from sql_assistant.mcp_server import build_mcp_server


class FakeBackend:
    def list_schemas(self):
        return ["public"]

    def list_tables(self, schema):
        return ["users"]

    def describe_table(self, schema, table):
        return [{"name": "id", "type": "integer", "nullable": False, "pk": True, "fk_ref": None}]

    def run_readonly(self, sql, max_rows):
        return [{"id": 1}], False


class FakeCompletions:
    def __init__(self, content):
        self.content = content

    def create(self, **kwargs):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


def make_server(llm_content: str = "```sql\nSELECT id FROM users\n```", tmp_path=None):
    """Hilfsfunktion: schreibt temp config und baut Server mit Fakes."""
    cfg_file = (tmp_path or Path("/tmp")) / "config.yaml"
    cfg_file.write_text(
        "llm: {model: m, base_url: u, api_key: k}\n"
        "databases: {pg1: {type: postgres, host: h, user: u, password: p, database: d}}\n",
        encoding="utf-8",
    )
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions(llm_content)))
    server = build_mcp_server(
        str(cfg_file),
        backend_overrides={"pg1": FakeBackend()},
        client_overrides={"pg1": fake_client},
    )
    return server, fake_client


def test_tools_registered(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "llm: {model: m, base_url: u, api_key: k}\n"
        "databases: {pg1: {type: postgres, host: h, user: u, password: p, database: d}}\n",
        encoding="utf-8",
    )
    server = build_mcp_server(str(cfg_file), backend_overrides={"pg1": FakeBackend()},
                              client_overrides={"pg1": SimpleNamespace(chat=SimpleNamespace(
                                  completions=FakeCompletions("```sql\nSELECT 1\n```")))})
    tools = server._tool_manager._tools
    assert {"generate_sql", "describe_schema", "run_query"} <= set(tools)


def test_run_query_guard_blocks(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "llm: {model: m, base_url: u, api_key: k}\n"
        "databases: {pg1: {type: postgres, host: h, user: u, password: p, database: d}}\n",
        encoding="utf-8",
    )
    server = build_mcp_server(str(cfg_file), backend_overrides={"pg1": FakeBackend()})
    tools = server._tool_manager._tools
    out = tools["run_query"].fn(database="pg1", sql="DROP TABLE users")
    assert "ABGELEHNT" in out


def test_generate_sql_returns_sql(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "llm: {model: m, base_url: u, api_key: k}\n"
        "databases: {pg1: {type: postgres, host: h, user: u, password: p, database: d}}\n",
        encoding="utf-8",
    )
    server = build_mcp_server(
        str(cfg_file),
        backend_overrides={"pg1": FakeBackend()},
        client_overrides={"pg1": SimpleNamespace(chat=SimpleNamespace(
            completions=FakeCompletions("```sql\nSELECT id FROM users\n```")))},
    )
    tools = server._tool_manager._tools
    out = tools["generate_sql"].fn(prompt="Zeige User-IDs", database="pg1")
    assert out == "SELECT id FROM users"


def test_describe_schema_lists_tables(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "llm: {model: m, base_url: u, api_key: k}\n"
        "databases: {pg1: {type: postgres, host: h, user: u, password: p, database: d}}\n",
        encoding="utf-8",
    )
    server = build_mcp_server(str(cfg_file), backend_overrides={"pg1": FakeBackend()})
    tools = server._tool_manager._tools
    out = tools["describe_schema"].fn(database="pg1")
    assert "public: users" in out


def test_unknown_database_in_tool(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "llm: {model: m, base_url: u, api_key: k}\n"
        "databases: {pg1: {type: postgres, host: h, user: u, password: p, database: d}}\n",
        encoding="utf-8",
    )
    server = build_mcp_server(str(cfg_file), backend_overrides={"pg1": FakeBackend()})
    tools = server._tool_manager._tools
    out = tools["generate_sql"].fn(prompt="x", database="nope")
    assert "unbekannte Datenbank" in out