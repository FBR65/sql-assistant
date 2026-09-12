"""Configuration model for sql-assistant. Loads config.yaml into typed Pydantic models.

Spec S1: user provides llm.model / llm.base_url / llm.api_key, database connections and
security switches in one YAML file.
"""
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator


class LLMConfig(BaseModel):
    model: str
    base_url: str
    api_key: str
    temperature: float = 0.0
    max_tokens: int = 2048


class DatabaseConfig(BaseModel):
    type: str  # "postgres" | "mysql" | "oracle" | "snowflake"
    host: str | None = None
    port: int | None = None
    user: str | None = None
    password: str | None = None
    database: str | None = None
    schema_: str | None = Field(None, alias="schema")
    account: str | None = None
    warehouse: str | None = None
    role: str | None = None
    dsn: str | None = None

    @field_validator("type")
    @classmethod
    def known_type(cls, v: str) -> str:
        if v not in {"postgres", "mysql", "oracle", "snowflake"}:
            raise ValueError(f"unbekannter Backend-Typ: {v}")
        return v


class SecurityConfig(BaseModel):
    allow_ddl: bool = False
    max_rows: int = 1000


class AppConfig(BaseModel):
    llm: LLMConfig
    databases: dict[str, DatabaseConfig]
    security: SecurityConfig = SecurityConfig()


def load_config(path: str = "config.yaml") -> AppConfig:
    """Load and validate a YAML config file."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return AppConfig.model_validate(raw)