from typing import Optional, TypedDict

from groq import AsyncGroq
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.rag_agent import RagAgent
from backend.agents.sql_agent import SqlAgent
from backend.agents.ticket_agent import TicketAgent
from backend.core.config import settings
from backend.core.mcp_context import add_message_to_history, get_context, update_context
from backend.ethics.audit_logger import log_request
from backend.ethics.hallucination_guard import verify as verify_hallucination
from backend.ethics.pii_guard import scan_and_mask
from backend.prompts.prompts import ROUTER_PROMPT

_client = AsyncGroq(api_key=settings.groq_api_key)
_rag, _sql, _ticket = RagAgent(), SqlAgent(), TicketAgent()
_BADGE = {"RAG": "[Policy]", "SQL": "[Orders]", "TICKET": "[Support]", "VISION": "[Upload]", "GENERAL": "[IntelliRetail]"}


class AgentState(TypedDict):
    message: str
    user_id: str
    user_role: str
    session_id: str
    intent: Optional[str]
    agent_result: Optional[dict]
    final_response: Optional[str]
    pii_detected: bool
    chunks_used: list[str]
    db_session: object


async def classify_intent_node(state: AgentState) -> AgentState:
    r = await _client.chat.completions.create(
        model=settings.groq_model_fast, temperature=0,
        messages=[{"role": "user", "content": ROUTER_PROMPT.format(
            user_role=state["user_role"], message=state["message"]
        )}],
    )
    intent = r.choices[0].message.content.strip().upper()
    state["intent"] = intent if intent in {"RAG", "SQL", "VISION", "TICKET", "GENERAL"} else "GENERAL"
    return state


async def run_agent_node(state: AgentState) -> AgentState:
    intent, msg, db = state["intent"], state["message"], state["db_session"]
    ctx = {"user_id": state["user_id"], "user_role": state["user_role"]}
    if intent == "RAG":
        result = await _rag.answer(msg, state["user_role"], db)
        state["chunks_used"] = result.get("chunks", [])
    elif intent == "SQL":
        result = await _sql.query(msg, ctx, db)
    elif intent == "TICKET":
        result = await _ticket.triage(msg)
    else:
        r = await _client.chat.completions.create(
            model=settings.groq_model, temperature=0.5,
            messages=[
                {"role": "system", "content": "You are IntelliRetail, a helpful retail assistant. Be friendly for customers, professional for vendors."},
                {"role": "user", "content": msg},
            ],
        )
        result = {"answer": r.choices[0].message.content}
    state["agent_result"] = result
    return state


async def check_ethics_node(state: AgentState) -> AgentState:
    if state["intent"] == "RAG":
        result = state.get("agent_result", {})
        v = verify_hallucination(result.get("answer", ""), state.get("chunks_used", []))
        if not v["is_verified"]:
            result["answer"] += " [Note: Some parts of this answer could not be verified against the source documents.]"
            state["agent_result"] = result
    return state


async def format_response_node(state: AgentState) -> AgentState:
    result = state.get("agent_result", {})
    text = result.get("answer") or result.get("summary") or result.get("customer_message", "")
    source = result.get("source", "")
    
    # Use [Products] badge for product catalog responses
    if source == "product_catalog":
        badge = "[Products]"
    else:
        badge = _BADGE.get(state.get("intent", "GENERAL"), "[IntelliRetail]")
    
    state["final_response"] = f"{badge} {text}" + (f" [Source: {source}]" if source and source != "none" and source != "product_catalog" else "")
    return state


async def log_audit_node(state: AgentState) -> AgentState:
    await log_request(
        user_id=state.get("user_id"), query=state["message"],
        response=state.get("final_response", ""), agent_used=state.get("intent", "GENERAL"),
        pii_detected=state.get("pii_detected", False),
    )
    return state


async def process_message(
    message: str, user_id: str, user_role: str, session_id: str, db_session: AsyncSession,
) -> dict:
    """Process a user message through the orchestration pipeline without langgraph."""
    pii = scan_and_mask(message)
    state: AgentState = {
        "message": pii["original"], "user_id": user_id, "user_role": user_role,
        "session_id": session_id, "intent": None, "agent_result": None,
        "final_response": None, "pii_detected": pii["pii_detected"],
        "chunks_used": [], "db_session": db_session,
    }
    
    # Run the pipeline: classify -> run_agent -> check_ethics -> format -> log
    state = await classify_intent_node(state)
    state = await run_agent_node(state)
    state = await check_ethics_node(state)
    state = await format_response_node(state)
    state = await log_audit_node(state)
    
    # Update session history
    ctx = await get_context(session_id)
    if ctx:
        ctx = add_message_to_history(ctx, "user", message)
        ctx = add_message_to_history(ctx, "assistant", state.get("final_response", ""))
        await update_context(session_id, ctx)
    
    return {
        "response": state.get("final_response", "Sorry, I could not process that."),
        "intent": state.get("intent", "GENERAL"),
        "agent_used": state.get("intent", "GENERAL"),
        "source": state.get("agent_result", {}).get("source", ""),
    }
