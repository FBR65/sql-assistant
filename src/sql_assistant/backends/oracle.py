"""Oracle backend via python-oracledb (thin mode, no Oracle client needed).
Read-only enforced via session-level flag + guard upstream (S5, S6).
"""
import oracledb

from ..config import DatabaseConfig
from .base import Backend, rows_to_dicts


class OracleBackend(Backend):
    def __init__(self, cfg: DatabaseConfig):
        # oracledb.connect(dsn="host:port/service") - either dsn or host/port/database
        self.dsn = cfg.dsn or f"{cfg.host}:{cfg.port or 1521}/{cfg.database}"
        self.user = cfg.user or ""
        self.password = cfg.password or ""
        self.default_schema = (cfg.schema_ or cfg.user or "").upper()

    def connect(self):
        conn = oracledb.connect(user=self.user, password=self.password, dsn=self.dsn)
        cur = conn.cursor()
        # S6: transaction-level read-only (Oracle allows SELECTs only to commit)
        cur.execute("SET TRANSACTION READ ONLY")
        cur.close()
        return conn

    def list_schemas(self) -> list[str]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT username FROM all_users "
                "WHERE oracle_maintained = 'N' ORDER BY username"
            )
            return [str(r[0]) for r in cur.fetchall()]
        finally:
            conn.close()

    def list_tables(self, schema: str) -> list[str]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT table_name FROM all_tables "
                "WHERE owner = :1 AND nested = 'NO' ORDER BY table_name",
                [schema.upper()],
            )
            return [str(r[0]) for r in cur.fetchall()]
        finally:
            conn.close()

    def describe_table(self, schema: str, table: str) -> list[dict]:
        conn = self.connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT c.column_name, c.data_type, c.nullable, "
                "(SELECT 'Y' FROM all_constraints tc "
                "  JOIN all_cons_columns kcu ON tc.constraint_name = kcu.constraint_name "
                "   AND tc.owner = kcu.owner "
                "  WHERE tc.owner = c.owner AND tc.table_name = c.table_name "
                "    AND tc.constraint_type = 'P' AND kcu.column_name = c.column_name "
                "  FETCH FIRST 1 ROW ONLY) pk, "
                "CAST(NULL AS VARCHAR2(128)) fk_ref "
                "FROM all_tab_columns c "
                "WHERE c.owner = :1 AND c.table_name = :2 ORDER BY c.column_id",
                [schema.upper(), table.upper()],
            )
            return [
                {"name": r[0], "type": r[1], "nullable": r[2] == "Y", "pk": r[3] == "Y", "fk_ref": r[4]}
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