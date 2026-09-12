"""FastAPI-Tests (Spec S7) mit Fake-Backend und Fake-LLM."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from sql_assistant.api import create_app
from sql_assistant.config import AppConfig, DatabaseConfig, LLMConfig, SecurityConfig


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
    def create(self, **kwargs):
        return SimpleNamespace(message=SimpleNamespace(content="```sql\nSELECT id FROM users\n```"))


class FakeClient:
    def __init__(self):
        self.chat = SimpleNamespace(completions=FakeCompletions())


def make_client() -> TestClient:
    cfg = AppConfig(
        llm=LLMConfig(model="m", base_url="u", api_key="k"),
        databases={"pg1": DatabaseConfig(type="postgres", host="h", user="u", password="p", database="d")},
        security=SecurityConfig(max_rows=100),
    )
    app = create_app(config=cfg)
    for a in app.state.assistants.values():
        a.client = FakeClient()  # Fake-LLM: keine echten API-Calls im Test
    return TestClient(app)


def test_health():
    tc = make_client()
    r = tc.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "backends": ["pg1"]}


def test_unknown_database_404():
    tc = make_client()
    assert tc.get("/api/databases/nope/metadata").status_code == 404
    r = tc.post("/api/query", json={"prompt": "x", "database": "nope"})
    assert r.status_code == 404


def test_metadata_endpoint():
    tc = make_client()
    r = tc.get("/api/databases/pg1/metadata")
    assert r.status_code == 200
    assert r.json() == {"public": ["users"]}


def test_table_endpoint():
    tc = make_client()
    r = tc.get("/api/databases/pg1/tables/users")
    assert r.status_code == 200
    assert r.json()[0]["name"] == "id" and r.json()[0]["pk"] is True


def test_query_execute_runs_guard_then_db():
    tc = make_client()
    r = tc.post("/api/query", json={"prompt": "Zeige alle User-IDs", "database": "pg1", "execute": True})
    assert r.status_code == 200
    body = r.json()
    assert body["query"] == "SELECT id FROM users"
    assert body["rows"] == [{"id": 1}]
    assert body["truncated"] is False


def test_query_guard_rejection():
    """LLM liefert DML -> Guard blockt, DB wird nie kontaktiert, Antwort enthält error."""
    tc = make_client()
    # Fake-LLM liefert diesmal DELETE
    for a in tc.app.state.assistants.values():
        a.client = FakeClient.__new__(FakeClient)
        a.client.chat = SimpleNamespace(
            completions=FakeCompletions.__new__(FakeCompletions)
        )
        a.client.chat.completions.content = "```sql\nDELETE FROM users\n```"

    class DeleteCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(message=SimpleNamespace(content="```sql\nDELETE FROM users\n```"))

    for a in tc.app.state.assistants.values():
        a.client.chat = SimpleNamespace(completions=DeleteCompletions())

    r = tc.post("/api/query", json={"prompt": "Lösche alles", "database": "pg1", "execute": True})
    assert r.status_code == 200
    body = r.json()
    assert "Guard abgewiesen" in body["error"]
    assert body["rows"] is None  # DB wurde nie erreicht