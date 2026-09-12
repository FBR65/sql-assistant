"""Tests für SQLAssistant-Kern (Spec S9): Guard wird VOR Ausführung durchlaufen."""

from types import SimpleNamespace

from sql_assistant.assistant import SQLAssistant
from sql_assistant.config import LLMConfig, SecurityConfig


class FakeBackend:
    def __init__(self):
        self.executed = []

    def list_schemas(self):
        return ["public"]

    def list_tables(self, schema):
        return ["users"]

    def describe_table(self, schema, table):
        return [{"name": "id", "type": "integer", "nullable": False, "pk": True, "fk_ref": None}]

    def run_readonly(self, sql, max_rows):
        self.executed.append(sql)
        return [{"id": 1}], False


class FakeCompletions:
    def __init__(self, content):
        self.content = content

    def create(self, **kwargs):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


class FakeClient:
    def __init__(self, content):
        self.chat = SimpleNamespace(completions=FakeCompletions(content))


def make_assistant(llm_sql: str) -> tuple[SQLAssistant, FakeBackend]:
    cfg = LLMConfig(model="m", base_url="u", api_key="k")
    backend = FakeBackend()
    assistant = SQLAssistant(cfg, backend, SecurityConfig(), default_schema="public")
    assistant.client = FakeClient(llm_sql)
    return assistant, backend


def test_execute_runs_valid_sql():
    a, backend = make_assistant("```sql\nSELECT id FROM users\n```")
    result = a.execute("Zeige alle User-IDs", dialect_hint="PostgreSQL")
    assert result["rows"] == [{"id": 1}]
    assert backend.executed == ["SELECT id FROM users"]


def test_execute_rejects_dml_before_db():
    a, backend = make_assistant("```sql\nDELETE FROM users\n```")
    result = a.execute("Lösche alle User", dialect_hint="PostgreSQL")
    assert "Guard abgewiesen" in result["error"]
    assert backend.executed == []  # S5: DB hat das Statement nie gesehen


def test_run_manual_guard_blocks():
    a, backend = make_assistant("")
    result = a.run_manual("DROP TABLE users")
    assert "Guard abgewiesen" in result["error"]
    assert backend.executed == []


def test_run_manual_allows_select():
    a, backend = make_assistant("")
    result = a.run_manual("SELECT 1")
    assert result["rows"] == [{"id": 1}]


def test_schema_context_in_prompt():
    captured = {}

    def fake_generate(client, cfg, system_prompt, user_prompt):
        captured["system"] = system_prompt
        captured["user"] = user_prompt
        return "SELECT 1", "x"

    import sql_assistant.assistant as mod
    original = mod.generate_sql
    mod.generate_sql = fake_generate
    try:
        a, backend = make_assistant("")
        a.generate("Zeige alle User", dialect_hint="PostgreSQL")
        assert "public.users" in captured["user"]
        assert "SELECT or WITH" in captured["system"]
    finally:
        mod.generate_sql = original