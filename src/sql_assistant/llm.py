"""LLM client: OpenAI-compatible endpoint driven entirely by user config (Spec S2).

The user configures model, base_url and api_key in config.yaml — no built-in defaults,
no fallback model chain. Works with OpenAI, Ollama-Cloud, vLLM, LiteLLM, etc.
"""
import re

from openai import OpenAI

from .config import LLMConfig

SQL_EXTRACTION = r"```(?:sql)?\s*\n(.*?)\n```"


def build_client(cfg: LLMConfig) -> OpenAI:
    """Build an OpenAI-compatible client using exactly the user's config values."""
    return OpenAI(base_url=cfg.base_url, api_key=cfg.api_key)


def generate_sql(client: OpenAI, cfg: LLMConfig, system_prompt: str, user_prompt: str) -> tuple[str, str]:
    """Call the configured model and extract the first ```sql code block.

    Returns (sql, response_text). sql is "" if no code block was found.
    """
    response = client.chat.completions.create(
        model=cfg.model,
        temperature=cfg.temperature,
        max_tokens=cfg.max_tokens,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    text = response.choices[0].message.content or ""
    match = re.search(SQL_EXTRACTION, text, re.DOTALL | re.IGNORECASE)
    sql = match.group(1).strip() if match else ""
    return sql, text