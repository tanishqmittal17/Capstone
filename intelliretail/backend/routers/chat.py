import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.orchestrator import process_message
from backend.core.auth import get_current_user
from backend.core.database import get_db_session
from backend.core.mcp_context import create_context, get_active_tools_for_role, get_context
from backend.models.db_models import User
from backend.models.schemas import ChatRequest

router = APIRouter()


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


async def _stream(message: str, user: User, session_id: str, db: AsyncSession):
    yield _sse({"type": "thinking", "content": "..."})
    try:
        result = await process_message(
            message=message, user_id=str(user.id),
            user_role=user.role, session_id=session_id, db_session=db,
        )
        yield _sse({
            "type": "response",
            "content": result["response"],
            "intent": result["intent"],
            "agent_used": result["agent_used"],
            "source": result.get("source", ""),
            "session_id": session_id,
        })
    except Exception as e:
        import traceback
        print(f"Chat error: {e}")
        traceback.print_exc()
        yield _sse({"type": "error", "content": f"Sorry, I encountered an error: {str(e)[:200]}"})
    yield _sse({"type": "done"})


@router.post("/")
async def chat_endpoint(
    req: ChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    sid = req.session_id or ""
    if not (sid and await get_context(sid)):
        ctx = await create_context(str(user.id), user.role, get_active_tools_for_role(user.role))
        sid = ctx["session_id"]
    return StreamingResponse(
        _stream(req.message, user, sid, db),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
