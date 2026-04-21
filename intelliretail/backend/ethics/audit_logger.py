import asyncio
import uuid
from datetime import datetime, timezone

from backend.core.database import AsyncSessionLocal
from backend.models.db_models import AuditLog


async def _write(user_id, query, response, agent_used, pii_detected):
    async with AsyncSessionLocal() as db:
        db.add(AuditLog(
            id=uuid.uuid4(),
            user_id=uuid.UUID(user_id) if user_id else None,
            query=query, response=response, agent_used=agent_used,
            pii_detected=pii_detected, timestamp=datetime.now(timezone.utc),
        ))
        await db.commit()


async def log_request(user_id, query, response, agent_used, pii_detected):
    asyncio.create_task(_write(user_id, query, response, agent_used, pii_detected))
