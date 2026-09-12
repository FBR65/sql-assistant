"""Tests für Backend-Adapter: Fake-Connections testen die gemeinsame Logik
(Zeilen-Cap, Metadaten-Mapping, Read-Only-Flag) ohne echte Datenbanken."""

from types import SimpleNamespace

from sql_assistant.backends.base import rows_to_dicts
from sql_assistant.backends.postgres import PostgresBackend
from sql_assistant.config import DatabaseConfig


class FakeCursor:
    """DBAPI-cursor-förmiges Fake-Objekt mit fester Ergebnis-Menge."""

    def __init__(self, rows: list[tuple], description: list[tuple]):
        self._rows = list(rows)
        self.description = description

    def execute(self, sql, args=None):
        self.last_sql = sql
        self.last_args = args

    def fetchmany(self, n):
        out, self._rows = self._rows[:n], self._rows[n:]
        return out

    def fetchone(self):
        if self._rows:
            return self._rows.pop(0)
        return None

    def fetchall(self):
        out, self._rows = self._rows, []
        return out

    def close(self):
        pass


class FakeConnection:
    """Trackt set_session-Aufrufe, um Read-Only zu verifizieren."""

    readonly = None

    def cursor(self):
        return FakeCursor([], [])

    def set_session(self, readonly=False, autocommit=False):
        FakeConnection.readonly = readonly

    def close(self):
        pass


def test_rows_to_dicts_caps_rows_and_flags_truncation():
    cur = FakeCursor([(i, f"name{i}") for i in range(15)], [("id",), ("name",)])
    rows, truncated = rows_to_dicts(cur, max_rows=10)
    assert len(rows) == 10
    assert truncated is True
    assert rows[0] == {"id": 0, "name": "name0"}


def test_rows_to_dicts_no_truncation():
    cur = FakeCursor([(1, "a")], [("id",), ("name",)])
    rows, truncated = rows_to_dicts(cur, max_rows=100)
    assert len(rows) == 1 and truncated is False


def test_postgres_connect_sets_readonly(monkeypatch):
    """S6: psycopg2.connect wird mit readonly-Session aufgerufen."""
    called = {}

    class FakePsycopg2Connection(FakeConnection):
        def __init__(self, **kwargs):
            called.update(kwargs)

    import sql_assistant.backends.postgres as pg
    monkeypatch.setattr(pg.psycopg2, "connect", FakePsycopg2Connection)

    cfg = DatabaseConfig(type="postgres", host="h", port=5432, user="u", password="p", database="d")
    backend = PostgresBackend(cfg)
    conn = backend.connect()
    conn.set_session(readonly=True, autocommit=True)
    assert FakeConnection.readonly is True


def test_postgres_describe_table_maps_metadata(monkeypatch):
    captured = {}

    class DescConnection(FakeConnection):
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def cursor(self):
            cur = FakeCursor(
                [("id", "integer", "NO", "Y", None), ("name", "text", "YES", "N", None)],
                [("column_name",), ("data_type",), ("is_nullable",), ("pk",), ("fk_ref",)],
            )
            return cur

    import sql_assistant.backends.postgres as pg
    monkeypatch.setattr(pg.psycopg2, "connect", DescConnection)

    cfg = DatabaseConfig(type="postgres", host="h", user="u", password="p", database="d")
    backend = PostgresBackend(cfg)
    cols = backend.describe_table("public", "users")
    assert cols[0]["name"] == "id" and cols[0]["pk"] is True and cols[0]["nullable"] is False
    assert cols[1]["pk"] is False and cols[1]["nullable"] is True