"""Tests for the LLM client (Spec S2): config values must reach the API call unchanged."""

from types import SimpleNamespace

from sql_assistant.config import LLMConfig
from sql_assistant.llm import build_client, generate_sql


class FakeCompletions:
    def __init__(self, content: str):
        self.content = content
        self.last_kwargs = None

    def create(self, **kwargs):
        self.last_kwargs = kwargs
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


class FakeClient:
    def __init__(self, content: str = "```sql\nSELECT 1\n```"):
        self.chat = SimpleNamespace(completions=FakeCompletions(content))
        self.base_url = None
        self.api_key = None


def test_build_client_uses_config_values():
    captured = {}

    class SpyOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    import sql_assistant.llm as llm_mod
    original = llm_mod.OpenAI
    llm_mod.OpenAI = SpyOpenAI
    try:
        cfg = LLMConfig(model="my-model", base_url="https://my.endpoint/v1", api_key="my-key")
        build_client(cfg)
        assert captured["base_url"] == "https://my.endpoint/v1"
        assert captured["api_key"] == "my-key"
    finally:
        llm_mod.OpenAI = original


def test_generate_sql_extracts_block_and_sends_config():
    cfg = LLMConfig(model="test-model", base_url="https://x/v1", api_key="k", temperature=0.25, max_tokens=777)
    client = FakeClient("Hier ist die Query:\n```sql\nSELECT a, b FROM t WHERE x = 1\n```\nErklärung folgt.")

    sql, text = generate_sql(client, cfg, "system prompt", "user prompt")

    assert sql == "SELECT a, b FROM t WHERE x = 1"
    assert "Erklärung folgt" in text
    kw = client.chat.completions.last_kwargs
    assert kw["model"] == "test-model"          # S2: exakt das konfigurierte Modell
    assert kw["temperature"] == 0.25
    assert kw["max_tokens"] == 777
    assert kw["messages"][0]["role"] == "system"
    assert kw["messages"][1]["content"] == "user prompt"


def test_generate_sql_no_codeblock_returns_empty_sql():
    cfg = LLMConfig(model="m", base_url="u", api_key="k")
    client = FakeClient("Leider kann ich dazu keine Query generieren.")
    sql, text = generate_sql(client, cfg, "sys", "usr")
    assert sql == ""
    assert "Leider" in text