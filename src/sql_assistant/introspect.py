"""Schema-Introspection: pulls relevant table metadata into the LLM context (Spec S4)."""
import re


def _keyword_match(prompt: str, names: list[str]) -> str | None:
    """Find the first schema/table name mentioned in the prompt (case-insensitive word match)."""
    p = prompt.lower()
    for name in names:
        if re.search(rf"\b{re.escape(name.lower())}\b", p):
            return name
    return None


def build_schema_context(
    backend,
    prompt: str,
    default_schema: str,
    max_tables: int = 20,
    max_chars: int = 8000,
) -> str:
    """Build a compact text block describing relevant tables for the LLM prompt.

    Strategy: match schema names in the prompt; else use default_schema.
    Then list up to max_tables tables with columns, capped at max_chars total.
    """
    schemas = backend.list_schemas()
    target = _keyword_match(prompt, schemas) or default_schema

    tables = backend.list_tables(target)[:max_tables]

    lines: list[str] = []
    total = 0
    for table in tables:
        cols = backend.describe_table(target, table)
        col_str = ", ".join(
            f"{c['name']} {c['type']}" + (" PK" if c.get("pk") else "") for c in cols
        )
        block = f"TABLE {target}.{table} ({col_str})"
        if total + len(block) > max_chars:
            lines.append(f"... ({len(tables) - len(lines)} weitere Tabellen aus Platzgruenden weggelassen)")
            break
        lines.append(block)
        total += len(block)

    return "\n".join(lines) if lines else f"Keine Tabellen gefunden in Schema {target}"