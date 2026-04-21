import json
import uuid

from backend.core.config import settings

try:
    import redis.asyncio as aioredis
    _redis_module_available = True
except ImportError:
    aioredis = None  # type: ignore[assignment]
    _redis_module_available = False

TTL = 7200  # 2 hours

# In-memory fallback when Redis is unavailable
_memory_store: dict[str, str] = {}
_redis_available: bool | None = None
_warning_shown: bool = False


async def _redis():
    """Get Redis connection or None if unavailable."""
    global _redis_available, _warning_shown
    if not _redis_module_available:
        if not _warning_shown:
            print("ℹ️  redis package not installed, using in-memory sessions (chat history will be lost on restart)")
            _warning_shown = True
        _redis_available = False
        return None
    try:
        r = await aioredis.from_url(settings.redis_url, decode_responses=True)
        # Test connection
        await r.ping()
        if _redis_available is False:
            print("✅ Redis connection restored")
        _redis_available = True
        return r
    except Exception as e:
        if _redis_available is not False and not _warning_shown:
            print(f"ℹ️  Redis unavailable, using in-memory sessions (chat history will be lost on restart)")
            _warning_shown = True
        _redis_available = False
        return None


def _key(sid: str) -> str:
    return f"intelliretail:session:{sid}"


async def create_context(user_id: str, user_role: str, active_tools: list[str]) -> dict:
    sid = str(uuid.uuid4())
    ctx = {"session_id": sid, "user_id": user_id, "user_role": user_role,
           "last_5_messages": [], "active_tools": active_tools, "preferences": {}}
    
    r = await _redis()
    if r:
        try:
            await r.set(_key(sid), json.dumps(ctx), ex=TTL)
            await r.aclose()
        except Exception:
            _memory_store[_key(sid)] = json.dumps(ctx)
    else:
        _memory_store[_key(sid)] = json.dumps(ctx)
    
    return ctx


async def get_context(session_id: str) -> dict | None:
    r = await _redis()
    if r:
        try:
            raw = await r.get(_key(session_id))
            await r.aclose()
            return json.loads(raw) if raw else None
        except Exception:
            raw = _memory_store.get(_key(session_id))
            return json.loads(raw) if raw else None
    else:
        raw = _memory_store.get(_key(session_id))
        return json.loads(raw) if raw else None


def add_message_to_history(ctx: dict, role: str, content: str) -> dict:
    ctx["last_5_messages"].append({"role": role, "content": content})
    ctx["last_5_messages"] = ctx["last_5_messages"][-5:]
    return ctx


async def update_context(session_id: str, ctx: dict) -> None:
    r = await _redis()
    if r:
        try:
            await r.set(_key(session_id), json.dumps(ctx), ex=TTL)
            await r.aclose()
        except Exception:
            _memory_store[_key(session_id)] = json.dumps(ctx)
    else:
        _memory_store[_key(session_id)] = json.dumps(ctx)


def get_active_tools_for_role(user_role: str) -> list[str]:
    if user_role == "customer":
        return ["RAG", "SQL", "VISION", "TICKET"]
    if user_role == "vendor":
        return ["RAG", "SQL", "REPORT"]
    return ["RAG", "SQL", "VISION", "TICKET", "REPORT"]
