"""Snowflake backend. Read-only role assumed; guard upstream (S5, S6)."""
import snowflake.connector

from ..config import DatabaseConfig
from .base import Backend, rows_to_dicts


class SnowflakeBackend(Backend):
    def __init__(self, cfg: DatabaseConfig):
        self.conn_kwargs = dict(
            account=cfg.account or "",
            user=cfg.user or "",
            password=cfg.password or "",
            database=cfg.database or "",
            warehouse=cfg.warehouse,
            role=cfg.role,
        )
        self.default_schema = cfg.schema_ or "PUBLIC"

    def connect(self):
        return snowflake.connector.connect(**self.conn_kwargs)

    def list_schemas(self) -> list[str]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT schema_name FROM information_schema.schemata "
                "WHERE schema_name NOT IN ('INFORMATION_SCHEMA') ORDER BY schema_name"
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
                (schema.upper(),),
            )
            return [str(r[0]) for r in cur.fetchall()]
        finally:
            conn.close()

    def describe_table(self, schema: str, table: str) -> list[dict]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT c.column_name, c.data_type, c.is_nullable, "
                "(SELECT 'Y' FROM information_schema.table_constraints tc "
                "  JOIN information_schema.key_column_usage kcu "
                "    ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema "
                "  WHERE tc.table_schema = c.table_schema AND tc.table_name = c.table_name "
                "    AND tc.constraint_type = 'PRIMARY KEY' AND kcu.column_name = c.column_name "
                "  LIMIT 1) AS pk, "
                "CAST(NULL AS VARCHAR) AS fk_ref "
                "FROM information_schema.columns c "
                "WHERE c.table_schema = %s AND c.table_name = %s ORDER BY c.ordinal_position",
                (schema.upper(), table.upper()),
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
            cur.execute(sql)
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchmany(max_rows)
            more = cur.fetchone() is not None
            return [dict(zip(cols, r)) for r in rows], more
        finally:
            conn.close()