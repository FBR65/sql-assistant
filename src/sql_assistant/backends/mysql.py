"""MySQL backend. Read-only enforced via session + guard upstream (S5, S6)."""
import mysql.connector

from ..config import DatabaseConfig
from .base import Backend, rows_to_dicts


class MySQLBackend(Backend):
    def __init__(self, cfg: DatabaseConfig):
        self.conn_kwargs = dict(
            host=cfg.host or "localhost",
            port=int(cfg.port or 3306),
            user=cfg.user or "",
            password=cfg.password or "",
            database=cfg.database or "",
        )
        self.default_schema = cfg.schema_ or cfg.database or ""

    def connect(self):
        return mysql.connector.connect(**self.conn_kwargs)

    def list_schemas(self) -> list[str]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT schema_name FROM information_schema.schemata "
                "WHERE schema_name NOT IN ('mysql', 'information_schema', 'performance_schema', 'sys') "
                "ORDER BY schema_name"
            )
            return [str(r[0]) for r in cur.fetchall()]
        finally:
            conn.close()

    def list_tables(self, schema: str) -> list[str]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = %s AND table_type = 'BASE TABLE' ORDER BY table_name",
                (schema,),
            )
            return [str(r[0]) for r in cur.fetchall()]
        finally:
            conn.close()

    def describe_table(self, schema: str, table: str) -> list[dict]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT c.column_name, c.column_type, c.is_nullable, "
                "(SELECT 'Y' FROM information_schema.table_constraints tc "
                "  JOIN information_schema.key_column_usage kcu "
                "    ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema "
                "  WHERE tc.table_schema = c.table_schema AND tc.table_name = c.table_name "
                "    AND tc.constraint_type = 'PRIMARY KEY' AND kcu.column_name = c.column_name "
                "  LIMIT 1) AS pk, "
                "CAST(NULL AS CHAR) AS fk_ref "
                "FROM information_schema.columns c "
                "WHERE c.table_schema = %s AND c.table_name = %s ORDER BY c.ordinal_position",
                (schema, table),
            )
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
            cur.execute("SET SESSION TRANSACTION READ ONLY")
            cur.execute(sql)
            return rows_to_dicts(cur, max_rows)
        finally:
            conn.close()