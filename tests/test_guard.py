"""Guard-Tests gegen echte Angriffs- und Legitim-Strings (Spec S5)."""

import pytest

from sql_assistant.guard import check_sql

CASES = [
    # (sql, expected_ok, allow_ddl)
    ("SELECT * FROM t", True, False),
    ("WITH c AS (SELECT 1) SELECT * FROM c", True, False),
    ("select 1", True, False),
    ("  SELECT a FROM t WHERE x = 'y' ", True, False),
    ("SELECT 1; DROP TABLE t", False, False),
    ("SELECT 1; SELECT 2", False, False),
    ("INSERT INTO t VALUES (1)", False, False),
    ("DELETE FROM t", False, False),
    ("update t set a=1", False, False),
    ("TRUNCATE TABLE t", False, False),
    ("MERGE INTO t USING s ON t.id = s.id WHEN MATCHED THEN UPDATE SET a = 1", False, False),
    ("EXEC poc", False, False),
    ("CALL my_proc()", False, False),
    ("GRANT SELECT ON t TO u", False, False),
    ("SET search_path = 'evil'", False, False),
    ("COPY t FROM '/tmp/x'", False, False),
    # DDL
    ("CREATE TABLE x (a int)", False, False),
    ("ALTER TABLE t DROP COLUMN a", False, False),
    ("DROP TABLE t", False, False),
    # DML versteckt im CTE
    ("WITH x AS (SELECT 1) INSERT INTO t SELECT * FROM x", False, False),
    # String-Literale, die wie DML aussehen: Guard lässt sie durch (SQL-Anweisung ist SELECT);
    # die eigentliche Sicherheit übernimmt der Read-Only-User.
    ("SELECT 'DELETE FROM x' FROM t", True, False),
    # allow_ddl=True öffnet DDL
    ("CREATE TABLE x (a int)", True, True),
    ("DROP TABLE t", True, True),
    ("ALTER TABLE t ADD b int", True, True),
    # DML bleibt auch mit allow_ddl verboten
    ("INSERT INTO t VALUES (1)", False, True),
    ("DELETE FROM t", False, True),
    ("SELECT 1 UNION SELECT secret FROM other", True, False),
    ("", False, False),
    ("   ", False, False),
    ("EXPLAIN ANALYZE SELECT 1", False, False),  # ANALYZE ist verboten
]


@pytest.mark.parametrize("sql,expected_ok,allow_ddl", CASES)
def test_guard_cases(sql, expected_ok, allow_ddl):
    ok, reason = check_sql(sql, allow_ddl=allow_ddl)
    assert ok == expected_ok, f"sql={sql!r} erwartete ok={expected_ok}, bekam {ok} ({reason})"


def test_guard_reason_names_keyword():
    ok, reason = check_sql("DELETE FROM t")
    assert not ok and "DELETE" in reason


def test_guard_reason_names_trailing_semicolon_ok():
    ok, reason = check_sql("SELECT 1;")
    assert ok, reason


def test_guard_multi_statement_names_reason():
    ok, reason = check_sql("SELECT 1; SELECT 2")
    assert not ok and "mehrere" in reason