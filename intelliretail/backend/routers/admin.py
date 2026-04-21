from fastapi import APIRouter
import asyncio

router = APIRouter()


@router.post("/seed")
async def start_seed():
    """Start the database seed in the background and return immediately."""
    try:
        # schedule background task
        from data.seed_database import seed_database

        asyncio.create_task(seed_database())
        return {"started": True, "message": "Seeding started in background."}
    except Exception as e:
        return {"started": False, "error": str(e)}
