"""Backend interface: every database adapter implements metadata queries and guarded
read-only execution (Spec S3, S6)."""
from abc import ABC, abstractmethod


class Backend(ABC):
    @abstractmethod
    def connect(self):
        """Open a connection (read-only enforced). Caller closes it."""

    @abstractmethod
    def list_schemas(self) -> list[str]:
        """List user-visible schema/database names (no system schemas)."""

    @abstractmethod
    def list_tables(self, schema: str) -> list[str]:
        """List base tables in the given schema."""

    @abstractmethod
    def describe_table(self, schema: str, table: str) -> list[dict]:
        """Column metadata: [{name, type, nullable, pk, fk_ref}] per column."""

    @abstractmethod
    def run_readonly(self, sql: str, max_rows: int) -> tuple[list[dict], bool]:
        """Execute a SELECT/WITH statement, return at most max_rows.

        Returns (rows, truncated) where truncated indicates more rows existed.
        """


def rows_to_dicts(cursor, max_rows: int) -> tuple[list[dict], bool]:
    """Shared helper: fetch up to max_rows from a DBAPI cursor as dicts."""
    cols = [d[0] for d in cursor.description] if cursor.description else []
    rows = cursor.fetchmany(max_rows)
    more = cursor.fetchone() is not None
    return [dict(zip(cols, r)) for r in rows], more