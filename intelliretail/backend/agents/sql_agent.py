from groq import AsyncGroq
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import settings
from backend.prompts.prompts import DATABASE_SCHEMA, SQL_GENERATION_PROMPT, SQL_SUMMARY_PROMPT

_client = AsyncGroq(api_key=settings.groq_api_key)
_BLOCKED = {"INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE"}


def _is_safe(sql: str) -> bool:
    s = sql.strip().upper()
    return s.startswith("SELECT") and not any(kw in s for kw in _BLOCKED)


class SqlAgent:
    """Converts natural-language questions into SQL, runs them, and summarizes results."""

    async def query(self, question: str, user_context: dict, db: AsyncSession) -> dict:
        # 1 — generate SQL
        sql = (await _client.chat.completions.create(
            model=settings.groq_model_fast, temperature=0,
            messages=[{"role": "user", "content": SQL_GENERATION_PROMPT.format(
                user_id=user_context.get("user_id", ""), store_id=user_context.get("store_id", ""),
                schema=DATABASE_SCHEMA, question=question,
            )}],
        )).choices[0].message.content.strip()

        if not _is_safe(sql):
            return {"summary": "I can only read data — I cannot make changes to the database.", "raw_data": [], "sql_used": sql}

        # 2 — run the query
        result = await db.execute(text(sql))
        rows = result.fetchall()
        if not rows:
            return {"summary": "I found no data matching your question.", "raw_data": [], "sql_used": sql}
        data = [dict(zip(result.keys(), row)) for row in rows]

        # 3 — summarize in plain English
        summary = (await _client.chat.completions.create(
            model=settings.groq_model, temperature=0.2,
            messages=[{"role": "user", "content": SQL_SUMMARY_PROMPT.format(
                user_role=user_context.get("user_role", "customer"), results=str(data), question=question,
            )}],
        )).choices[0].message.content
        return {"summary": summary, "raw_data": data, "sql_used": sql}
