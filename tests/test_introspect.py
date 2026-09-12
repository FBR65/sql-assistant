"""Tests für Schema-Introspection (Spec S4)."""

from sql_assistant.introspect import build_schema_context


class FakeBackend:
    def __init__(self, schemas, tables_by_schema, columns_by_table):
        self._schemas = schemas
        self._tables = tables_by_schema
        self._cols = columns_by_table
        self.describe_calls = []

    def list_schemas(self):
        return list(self._schemas)

    def list_tables(self, schema):
        return list(self._tables.get(schema, []))

    def describe_table(self, schema, table):
        self.describe_calls.append((schema, table))
        return self._cols.get(table, [])


def make_backend(schemas=("public", "analytics"), tables=None, cols=None):
    tables = tables or {"public": ["users", "orders"], "analytics": ["daily_stats"]}
    cols = cols or {
        "users": [
            {"name": "id", "type": "integer", "nullable": False, "pk": True, "fk_ref": None},
            {"name": "email", "type": "text", "nullable": True, "pk": False, "fk_ref": None},
        ],
        "orders": [
            {"name": "id", "type": "integer", "nullable": False, "pk": True, "fk_ref": None},
            {"name": "user_id", "type": "integer", "nullable": False, "pk": False, "fk_ref": "users.id"},
        ],
        "daily_stats": [{"name": "day", "type": "date", "nullable": False, "pk": True, "fk_ref": None}],
    }
    return FakeBackend(schemas, tables, cols)


def test_keyword_match_selects_schema():
    b = make_backend()
    ctx = build_schema_context(b, "Zeige mir Daily Stats vom analytics-Schema", "public")
    assert "analytics.daily_stats" in ctx
    assert b.describe_calls[0] == ("analytics", "daily_stats")


def test_fallback_to_default_schema():
    b = make_backend()
    ctx = build_schema_context(b, "Zeige alle Kunden", "public")
    assert "public.users" in ctx and "public.orders" in ctx


def test_max_tables_cap():
    b = FakeBackend(
        schemas=("public",),
        tables={"public": [f"t{i}" for i in range(50)]},
        cols={f"t{i}": [{"name": "a", "type": "int", "nullable": False, "pk": True, "fk_ref": None}] for i in range(50)},
    )
    ctx = build_schema_context(b, "Zeige was", "public", max_tables=10)
    assert "t9" in ctx and "t10 " not in ctx and "t10(" not in ctx


def test_max_chars_cap():
    b = FakeBackend(
        schemas=("public",),
        tables={"public": [f"very_long_table_name_{i}" for i in range(50)]},
        cols={
            f"very_long_table_name_{i}": [
                {"name": f"col_{j}", "type": "varchar(255)", "nullable": False, "pk": False, "fk_ref": None}
                for j in range(20)
            ]
            for i in range(50)
        },
    )
    ctx = build_schema_context(b, "Zeige was", "public", max_chars=3000)
    assert len(ctx) <= 3200  # kleines Delta für den Hinweis-String
    assert "weggelassen" in ctx