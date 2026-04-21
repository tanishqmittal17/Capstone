"""Pytest configuration and fixtures for testing."""

import asyncio
import os
from typing import AsyncGenerator, Generator

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from backend.core.auth import get_password_hash
from backend.core.database import get_db_session
from backend.main import app
from backend.models.db_models import Base, User, CustomerProfile, VendorProfile

# Test database URL (in-memory SQLite for tests)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"
TEST_SYNC_DATABASE_URL = "sqlite:///:memory:"

# Create async engine for tests
test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestAsyncSessionLocal = async_sessionmaker(
    test_engine, class_=AsyncSession, expire_on_commit=False
)


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create an event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Create a fresh database session for each test."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async with TestAsyncSessionLocal() as session:
        yield session
        await session.rollback()


@pytest.fixture(scope="function")
def client(db_session: AsyncSession) -> Generator:
    """Create a test client with dependency overrides."""
    
    async def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db_session] = override_get_db
    
    with TestClient(app) as test_client:
        yield test_client
    
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def test_customer_user(db_session: AsyncSession):
    """Create a test customer user."""
    user = User(
        email="customer@test.com",
        password_hash=get_password_hash("testpass123"),
        role="customer"
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    
    profile = CustomerProfile(
        user_id=user.id,
        name="Test Customer",
        phone="+1234567890",
        loyalty_points=100,
        loyalty_tier="bronze"
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    
    return {"user": user, "profile": profile, "password": "testpass123"}


@pytest_asyncio.fixture
async def test_vendor_user(db_session: AsyncSession):
    """Create a test vendor user."""
    user = User(
        email="vendor@test.com",
        password_hash=get_password_hash("vendorpass123"),
        role="vendor"
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    
    profile = VendorProfile(
        user_id=user.id,
        store_name="Test Store",
        store_id="STORE001"
    )
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(profile)
    
    return {"user": user, "profile": profile, "password": "vendorpass123"}


@pytest_asyncio.fixture
async def test_admin_user(db_session: AsyncSession):
    """Create a test admin user."""
    user = User(
        email="admin@test.com",
        password_hash=get_password_hash("adminpass123"),
        role="admin"
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    
    return {"user": user, "password": "adminpass123"}


@pytest.fixture
def customer_token(client: TestClient, test_customer_user) -> str:
    """Get authentication token for customer."""
    response = client.post(
        "/auth/login",
        data={
            "username": "customer@test.com",
            "password": "testpass123"
        }
    )
    return response.json()["access_token"]


@pytest.fixture
def vendor_token(client: TestClient, test_vendor_user) -> str:
    """Get authentication token for vendor."""
    response = client.post(
        "/auth/login",
        data={
            "username": "vendor@test.com",
            "password": "vendorpass123"
        }
    )
    return response.json()["access_token"]


@pytest.fixture
def admin_token(client: TestClient, test_admin_user) -> str:
    """Get authentication token for admin."""
    response = client.post(
        "/auth/login",
        data={
            "username": "admin@test.com",
            "password": "adminpass123"
        }
    )
    return response.json()["access_token"]
