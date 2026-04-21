import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import create_access_token, hash_password, verify_password
from backend.core.database import get_db_session
from backend.models.db_models import CustomerProfile, User, VendorProfile
from backend.models.schemas import LoginRequest, RegisterRequest, TokenResponse

router = APIRouter()


async def _get_user(email: str, db: AsyncSession) -> User | None:
    return (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()


@router.post("/register", status_code=201)
async def register_user(req: RegisterRequest, db: AsyncSession = Depends(get_db_session)) -> dict:
    if await _get_user(req.email, db):
        raise HTTPException(400, "Email already registered")
    if req.role not in ("customer", "vendor"):
        raise HTTPException(400, "Role must be 'customer' or 'vendor'")

    user = User(id=uuid.uuid4(), email=req.email, password_hash=hash_password(req.password), role=req.role)
    db.add(user)
    await db.flush()

    if req.role == "customer":
        db.add(CustomerProfile(id=uuid.uuid4(), user_id=user.id, name=req.name, phone=req.phone))
    else:
        db.add(VendorProfile(id=uuid.uuid4(), user_id=user.id, store_name=req.store_name, store_id=req.store_id))

    await db.commit()
    return {"message": "Account created successfully", "user_id": str(user.id)}


@router.post("/login", response_model=TokenResponse)
async def login_user(req: LoginRequest, db: AsyncSession = Depends(get_db_session)) -> TokenResponse:
    user = await _get_user(req.email, db)
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    token = create_access_token(str(user.id), user.role)
    return TokenResponse(access_token=token, token_type="bearer", role=user.role, user_id=str(user.id))
