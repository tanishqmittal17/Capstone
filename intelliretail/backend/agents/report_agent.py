import asyncio
import json

try:
    import autogen
    _autogen_available = True
except ImportError:
    autogen = None  # type: ignore
    _autogen_available = False

from backend.core.config import settings
from backend.prompts.prompts import DATA_ANALYST_PROMPT, VISUALIZER_PROMPT

_LLM = {
    "config_list": [{
        "model": settings.groq_model,
        "api_key": settings.groq_api_key,
        "base_url": "https://api.groq.com/openai/v1",
    }],
    "temperature": 0.2,
}


def _parse_json(text: str) -> dict:
    try:
        s, e = text.find("{"), text.rfind("}") + 1
        return json.loads(text[s:e])
    except Exception:
        return {}


def _run_autogen(sales_json: str) -> dict:
    """A2A: DataAnalyst writes 5 insights, Visualizer converts them to Plotly JSON."""
    if not _autogen_available:
        return {"insights": ["autogen not installed — install pyautogen to enable AI reports"], "chart_json": {}}
    analyst = autogen.AssistantAgent(
        "DataAnalyst", llm_config=_LLM,
        system_message=DATA_ANALYST_PROMPT.format(sales_data=sales_json),
    )
    viz = autogen.AssistantAgent(
        "Visualizer", llm_config=_LLM,
        system_message=VISUALIZER_PROMPT.format(sales_data=sales_json, insights="{insights}"),
        is_termination_msg=lambda m: "REPORT_DONE" in (m.get("content") or ""),
    )
    proxy = autogen.UserProxyAgent("UserProxy", human_input_mode="NEVER", max_consecutive_auto_reply=4, code_execution_config=False)
    gc = autogen.GroupChat(agents=[proxy, analyst, viz], messages=[], max_round=4)
    proxy.initiate_chat(autogen.GroupChatManager(groupchat=gc, llm_config=_LLM),
                        message=f"Analyze this sales data:\n{sales_json}")
    insights, chart = [], {}
    for msg in gc.messages:
        content = msg.get("content") or ""
        if msg.get("name") == "DataAnalyst" and not insights:
            insights = [l.strip() for l in content.split("\n") if l.strip().startswith("-")][:5]
        if msg.get("name") == "Visualizer" and not chart:
            chart = _parse_json(content)
    return {"insights": insights, "chart_json": chart}


class ReportAgent:
    """Generates vendor sales reports using two AutoGen agents (A2A)."""

    async def generate_report(self, sales_data: dict) -> dict:
        result = await asyncio.to_thread(_run_autogen, json.dumps(sales_data, indent=2, default=str))
        total, orders = sales_data.get("total_revenue", 0.0), sales_data.get("total_orders", 0)
        return {
            **result,
            "kpis": {
                "total_revenue": round(total, 2),
                "total_orders": orders,
                "avg_order_value": round(total / orders, 2) if orders else 0.0,
                "top_product": sales_data.get("top_product", "N/A"),
            },
        }
