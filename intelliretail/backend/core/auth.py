"""
This file handles authentication for IntelliRetail: password hashing, JWT tokens, and user verification.
It connects to core/config.py and core/database.py and is used by routers/auth.py and all protected routes.
"""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import settings
from backend.core.database import get_db_session
from backend.models.db_models import User

# Password hashing using a stable PBKDF2 SHA-256 backend to avoid bcrypt build/runtime issues.
password_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

# OAuth2 scheme — reads the Bearer token from the Authorization header.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


# Hash a plain text password before storing it in the database.
def hash_password(plain_password: str) -> str:
    """Return a secure hash of the given password using PBKDF2-SHA256."""
    return password_context.hash(plain_password)


# Check if a plain text password matches the stored hash.
def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Return True if the password matches the hash, False otherwise."""
    return password_context.verify(plain_password, hashed_password)


# Create a signed JWT token that contains the user's ID and role.
def create_access_token(user_id: str, user_role: str) -> str:
    """Build and return a signed JWT with expiry for the given user."""
    expiry_time = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    token_payload = {
        "sub": user_id,
        "role": user_role,
        "exp": expiry_time,
    }
    return jwt.encode(token_payload, settings.secret_key, algorithm=settings.algorithm)


# Decode a JWT token and return its payload as a dictionary.
def decode_access_token(token: str) -> dict:
    """Decode the token or raise 401 if it is invalid or expired."""
    try:
        payload = jwt.decode(
            token, settings.secret_key, algorithms=[settings.algorithm]
        )
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )


# FastAPI dependency: load the current logged-in user from the JWT token.
async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db_session: AsyncSession = Depends(get_db_session),
) -> User:
    """Decode the token, find the user in DB, and return them."""
    payload = decode_access_token(token)
    user_id_string = payload.get("sub")
    if not user_id_string:
        raise HTTPException(status_code=401, detail="Invalid token payload")
    result = await db_session.execute(
        select(User).where(User.id == uuid.UUID(user_id_string))
    )
    found_user = result.scalar_one_or_none()
    if not found_user:
        raise HTTPException(status_code=401, detail="User not found")
    return found_user


# FastAPI dependency: only allow customers to use the route.
async def require_customer(
    current_user: User = Depends(get_current_user),
) -> User:
    """Raise 403 if the logged-in user is not a customer."""
    if current_user.role != "customer":
        raise HTTPException(
            status_code=403, detail="Customer access required"
        )
    return current_user


# FastAPI dependency: only allow vendors to use the route.
async def require_vendor(
    current_user: User = Depends(get_current_user),
) -> User:
    """Raise 403 if the logged-in user is not a vendor."""
    if current_user.role != "vendor":
        raise HTTPException(
            status_code=403, detail="Vendor access required"
        )
    return current_user
