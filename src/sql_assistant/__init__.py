"""SQL-Assistant package: natural-language SQL with schema introspection, regex guard, and
guarded execution for PostgreSQL, MySQL, Oracle, Snowflake. Exposed via FastAPI and MCP 2.0."""
from sql_assistant.config import AppConfig, DatabaseConfig, LLMConfig, SecurityConfig, load_config

__all__ = [
    "AppConfig",
    "DatabaseConfig",
    "LLMConfig",
    "SecurityConfig",
    "load_config",
]
__version__ = "0.1.0"