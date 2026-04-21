import json

from groq import AsyncGroq

from backend.core.config import settings
from backend.prompts.prompts import TICKET_TRIAGE_PROMPT

_client = AsyncGroq(api_key=settings.groq_api_key)
_PRIORITIES = {"low", "medium", "high", "urgent"}
_TYPES = {"defective", "wrong_item", "poor_quality", "missing_parts", "other"}


def _parse(text: str) -> dict:
    try:
        s, e = text.find("{"), text.rfind("}") + 1
        data = json.loads(text[s:e])
    except Exception:
        data = {}
    if data.get("priority") not in _PRIORITIES:
        data["priority"] = "medium"
    if data.get("issue_type") not in _TYPES:
        data["issue_type"] = "other"
    data.setdefault("suggested_action", "Contact the customer to resolve the issue.")
    data.setdefault("customer_message", "We have received your complaint and will respond shortly.")
    return data


class TicketAgent:
    """Triages customer complaints — classifies, prioritizes, and drafts a reply."""

    async def triage(self, complaint_text: str, photo_analysis: dict | None = None) -> dict:
        prompt = TICKET_TRIAGE_PROMPT.format(
            complaint_text=complaint_text,
            photo_analysis=str(photo_analysis) if photo_analysis else "None provided",
        )
        r = await _client.chat.completions.create(
            model=settings.groq_model, temperature=0.1,
            messages=[{"role": "user", "content": prompt}],
        )
        return _parse(r.choices[0].message.content)
