"""SQLAssistant core orchestration (Spec S9): introspect → prompt → LLM → guard → execute."""
from .guard import check_sql
from .introspect import build_schema_context
from .llm import build_client, generate_sql


class SQLAssistant:
    """One instance per database. Shared by FastAPI and MCP layers (S9)."""

    def __init__(self, llm_cfg, backend, security, default_schema: str | None = None):
        self.llm_cfg = llm_cfg
        self.backend = backend
        self.security = security
        self.default_schema = default_schema
        self.client = build_client(llm_cfg)

    def _system_prompt(self, dialect_hint: str) -> str:
        return (
            "You are an expert SQL developer. Generate EXACTLY ONE read-only statement "
            "(SELECT or WITH) in the target dialect. Use ONLY the tables and columns listed "
            f"in the schema context — never invent objects. Target dialect: {dialect_hint}. "
            "Return the statement in a single ```sql code block."
        )

    def generate(self, prompt: str, dialect_hint: str = "PostgreSQL") -> dict:
        """Introspect schema, build prompt, call LLM, return {query, response_text}."""
        schema_ctx = build_schema_context(self.backend, prompt, self.default_schema or "public")
        system = self._system_prompt(dialect_hint)
        user = f"Prompt: {prompt}\n\n--- Schema-Kontext:\n{schema_ctx}"
        sql, text = generate_sql(self.client, self.llm_cfg, system, user)
        return {"query": sql, "response_text": text}

    def execute(self, prompt: str, dialect_hint: str = "PostgreSQL") -> dict:
        """generate + guard + run. Guard rejection returns {"error": ...} without DB call."""
        gen = self.generate(prompt, dialect_hint=dialect_hint)
        ok, reason = check_sql(gen["query"], self.security.allow_ddl)
        if not ok:
            return {"error": f"Guard abgewiesen: {reason}", "query": gen["query"]}
        rows, truncated = self.backend.run_readonly(gen["query"], self.security.max_rows)
        return {"query": gen["query"], "rows": rows, "truncated": truncated}

    def run_manual(self, sql: str) -> dict:
        """Run user-provided SQL through the same guard (MCP run_query path)."""
        ok, reason = check_sql(sql, self.security.allow_ddl)
        if not ok:
            return {"error": f"Guard abgewiesen: {reason}"}
        rows, truncated = self.backend.run_readonly(sql, self.security.max_rows)
        return {"rows": rows, "truncated": truncated}