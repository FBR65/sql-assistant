"""PostgreSQL backend (reference implementation). Read-only enforced twice:
1. psycopg2 session opened readonly=True (S6)
2. regex guard runs upstream in assistant/guard (S5)
"""
import psycopg2

from ..config import DatabaseConfig
from .base import Backend, rows_to_dicts


class PostgresBackend(Backend):
    QUERIES = {
        "schemas": (
            "SELECT schema_name FROM information_schema.schemata "
            "WHERE schema_name NOT IN ('pg_catalog', 'information_schema') "
            "AND schema_name NOT LIKE 'pg_toast%' AND schema_name NOT LIKE 'pg_temp%' "
            "ORDER BY schema_name"
        ),
        "tables": (
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = %s AND table_type = 'BASE TABLE' ORDER BY table_name"
        ),
        "columns": (
            "SELECT c.column_name, c.data_type, c.is_nullable, "
            "COALESCE((SELECT 'Y' FROM information_schema.table_constraints tc "
            "  JOIN information_schema.key_column_usage kcu "
            "    ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema "
            "  WHERE tc.table_schema = c.table_schema AND tc.table_name = c.table_name "
            "    AND tc.constraint_type = 'PRIMARY KEY' AND kcu.column_name = c.column_name), 'N') pk, "
            "NULL::text fk_ref "
            "FROM information_schema.columns c "
            "WHERE c.table_schema = %s AND c.table_name = %s ORDER BY c.ordinal_position"
        ),
    }

    def __init__(self, cfg: DatabaseConfig):
        self.conn_kwargs = dict(
            host=cfg.host or "localhost",
            port=int(cfg.port or 5432),
            user=cfg.user or "",
            password=cfg.password or "",
            dbname=cfg.database or "",
        )
        self.default_schema = cfg.schema_ or "public"

    def connect(self):
        conn = psycopg2.connect(**self.conn_kwargs)
        conn.set_session(readonly=True, autocommit=True)  # S6: read-only session
        return conn

    def list_schemas(self) -> list[str]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(self.QUERIES["schemas"])
            return [str(r[0]) for r in cur.fetchall()]
        finally:
            conn.close()

    def list_tables(self, schema: str) -> list[str]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(self.QUERIES["tables"], (schema,))
            return [str(r[0]) for r in cur.fetchall()]
        finally:
            conn.close()

    def describe_table(self, schema: str, table: str) -> list[dict]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(self.QUERIES["columns"], (schema, table))
            return [
                {"name": r[0], "type": r[1], "nullable": r[2] == "YES", "pk": r[3] == "Y", "fk_ref": r[4]}
                for r in cur.fetchall()
            ]
        finally:
            conn.close()

    def run_readonly(self, sql: str, max_rows: int) -> tuple[list[dict], bool]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(sql)
            return rows_to_dicts(cur, max_rows)
        finally:
            conn.close()