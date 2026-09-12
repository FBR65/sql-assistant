from sql_assistant.config import load_config


def test_load_minimal_config(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(
        """
llm: {model: gpt-4o-mini, base_url: https://api.openai.com/v1, api_key: sk-x}
databases:
  pg1: {type: postgres, host: localhost, user: u, password: p, database: d}
""",
        encoding="utf-8",
    )
    c = load_config(str(p))
    assert c.llm.model == "gpt-4o-mini"
    assert c.llm.base_url == "https://api.openai.com/v1"
    assert c.llm.api_key == "sk-x"
    assert c.security.max_rows == 1000
    assert c.security.allow_ddl is False
    assert c.databases["pg1"].type == "postgres"


def test_rejects_unknown_backend(tmp_path):
    import pytest

    p = tmp_path / "config.yaml"
    p.write_text(
        "llm: {model: m, base_url: u, api_key: k}\ndatabases: {x: {type: sqlite}}",
        encoding="utf-8",
    )
    with pytest.raises(Exception):
        load_config(str(p))


def test_schema_alias_and_optional_fields(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(
        """
llm: {model: m, base_url: u, api_key: k, temperature: 0.2, max_tokens: 512}
databases:
  sf1: {type: snowflake, account: xy, user: u, password: p, database: d, warehouse: w, role: r, schema: PUBLIC}
security: {allow_ddl: false, max_rows: 50}
""",
        encoding="utf-8",
    )
    c = load_config(str(p))
    assert c.databases["sf1"].schema_ == "PUBLIC"
    assert c.databases["sf1"].warehouse == "w"
    assert c.security.max_rows == 50
    assert c.llm.temperature == 0.2
    assert c.llm.max_tokens == 512