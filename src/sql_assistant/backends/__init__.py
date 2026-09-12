"""Backend factory: creates the right adapter per config entry."""
from ..config import DatabaseConfig
from .base import Backend
from .mysql import MySQLBackend
from .oracle import OracleBackend
from .postgres import PostgresBackend
from .snowflake import SnowflakeBackend

_REGISTRY = {
    "postgres": PostgresBackend,
    "mysql": MySQLBackend,
    "oracle": OracleBackend,
    "snowflake": SnowflakeBackend,
}


def get_backend(cfg: DatabaseConfig) -> Backend:
    """Build a Backend instance from a DatabaseConfig. Raises on unknown type."""
    cls = _REGISTRY.get(cfg.type)
    if cls is None:
        raise ValueError(f"unbekannter Backend-Typ: {cfg.type}")
    return cls(cfg)


__all__ = ["Backend", "get_backend", "PostgresBackend", "MySQLBackend", "OracleBackend", "SnowflakeBackend"]