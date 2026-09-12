"""Regex-Guard: whitelist + blacklist filter that runs BEFORE any execution (Spec S5).

Design decisions:
- Whitelist first token: SELECT or WITH only.
- Blacklist as keyword boundary match (\\b), case-insensitive.
- Multi-statement rejection: any internal semicolon.
- allow_ddl switch opens CREATE/ALTER/DROP (off by default).
"""
import re

FORBIDDEN_DML = (
    r"\b(INSERT|UPDATE|DELETE|MERGE|TRUNCATE|GRANT|REVOKE|CALL|EXEC|EXECUTE|"
    r"BEGIN|COMMIT|ROLLBACK|SAVEPOINT|SET|COPY|VACUUM|ANALYZE|REPLACE|UPSERT|LOCK|"
    r"COMMENT|FLASHBACK|PURGE|RENAME)\b"
)
FORBIDDEN_DDL = r"\b(CREATE|ALTER|DROP)\b"

ALLOWED_FIRST = {"SELECT", "WITH"}


def check_sql(sql: str, allow_ddl: bool = False) -> tuple[bool, str]:
    """Validate SQL before execution. Returns (ok, reason).

    ok=False means the statement MUST NOT reach the database.
    """
    if not sql or not sql.strip():
        return False, "leeres SQL"

    s = sql.strip()
    # strip trailing semicolon (single-statement convenience)
    if s.endswith(";"):
        s = s[:-1].strip()

    # multi-statement rejection: any internal semicolon (crude but intentional -
    # a semicolon inside a string literal is legal but unusual in analytical SQL)
    if ";" in s:
        return False, "mehrere Statements (; gefunden)"

    first = re.match(r"^\s*(\w+)", s, re.IGNORECASE)
    first_kw = first.group(1).upper() if first else ""
    allowed_first = ALLOWED_FIRST | ({"CREATE", "ALTER", "DROP"} if allow_ddl else set())
    if first_kw not in allowed_first:
        return False, f"erstes Token erlaubt nur SELECT/WITH, gefunden: {first_kw or 'nichts'}"

    forbidden_pattern = FORBIDDEN_DML + ("|" + FORBIDDEN_DDL if not allow_ddl else "")
    # Entferne String-Literale vor dem Keyword-Scan: DML-Wörter in '...' sind Daten, kein Code.
    stripped = re.sub(r"'(?:[^']|'')*'", "''", s)
    match = re.search(forbidden_pattern, stripped, re.IGNORECASE)
    if match:
        keyword = match.group(1).upper()
        if not allow_ddl and re.search(FORBIDDEN_DDL, s, re.IGNORECASE):
            ddl_match = re.search(FORBIDDEN_DDL, s, re.IGNORECASE)
            keyword = ddl_match.group(1).upper() if ddl_match else keyword
        return False, f"verbotenes Keyword: {keyword}"

    return True, "ok"