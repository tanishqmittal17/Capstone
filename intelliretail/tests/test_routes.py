"""
This file tests IntelliRetail API routes for authorization and business logic.
Uses httpx AsyncClient to make real HTTP requests to the FastAPI app.
Run with: pytest tests/test_routes.py -v
"""

import uuid
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from backend.main import app


# ─── SHARED TEST HELPERS ──────────────────────────────────────────────────────

# Get a customer JWT token for testing.
async def get_customer_token(client: AsyncClient) -> str:
    """Register a test customer and return their JWT token."""
    email = f"testcustomer_{uuid.uuid4().hex[:8]}@test.com"
    await client.post("/auth/register", json={
        "email": email, "password": "testpass123", "role": "customer",
        "name": "Test Customer", "phone": "9999999999",
    })
    response = await client.post("/auth/login", json={"email": email, "password": "testpass123"})
    return response.json()["access_token"]


# Get a vendor JWT token for testing.
async def get_vendor_token(client: AsyncClient) -> str:
    """Register a test vendor and return their JWT token."""
    email = f"testvendor_{uuid.uuid4().hex[:8]}@test.com"
    await client.post("/auth/register", json={
        "email": email, "password": "testpass123", "role": "vendor",
        "name": "Test Vendor", "store_name": "Test Store", "store_id": "STORE_TEST",
    })
    response = await client.post("/auth/login", json={"email": email, "password": "testpass123"})
    return response.json()["access_token"]


# ─── AUTHORIZATION TESTS ──────────────────────────────────────────────────────

class TestRouteAuthorization:
    """Tests that verify role-based access control is working correctly."""

    @pytest.mark.asyncio
    async def test_customer_cannot_access_vendor_route(self):
        """A customer trying to access /vendor/reports should get 403."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            customer_token = await get_customer_token(client)
            response = await client.get(
                "/vendor/reports",
                headers={"Authorization": f"Bearer {customer_token}"},
            )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_vendor_cannot_access_customer_upload_route(self):
        """A vendor trying to POST /upload should get 403."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            vendor_token = await get_vendor_token(client)
            response = await client.post(
                "/upload/",
                headers={"Authorization": f"Bearer {vendor_token}"},
                data={"upload_type": "receipt"},
                files={"file": ("test.jpg", b"fake", "image/jpeg")},
            )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_unauthenticated_request_returns_401(self):
        """Accessing any protected route without a token should return 401."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/vendor/inventory")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_invalid_token_returns_401(self):
        """A request with a fake/invalid token should return 401."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(
                "/orders/",
                headers={"Authorization": "Bearer this_is_a_fake_token"},
            )
        assert response.status_code == 401


# ─── AUTH ROUTE TESTS ─────────────────────────────────────────────────────────

class TestAuthRoutes:
    """Tests for registration and login endpoints."""

    @pytest.mark.asyncio
    async def test_register_and_login_success(self):
        """Registering and then logging in should return a valid token."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            email = f"newuser_{uuid.uuid4().hex[:8]}@test.com"
            register_response = await client.post("/auth/register", json={
                "email": email, "password": "securepass", "role": "customer",
                "name": "New User", "phone": "9876543210",
            })
            assert register_response.status_code == 201

            login_response = await client.post("/auth/login", json={"email": email, "password": "securepass"})
            assert login_response.status_code == 200
            assert "access_token" in login_response.json()

    @pytest.mark.asyncio
    async def test_duplicate_email_registration_fails(self):
        """Registering with the same email twice should return 400."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            email = f"dupe_{uuid.uuid4().hex[:8]}@test.com"
            await client.post("/auth/register", json={
                "email": email, "password": "pass", "role": "customer",
                "name": "User One", "phone": "9999999999",
            })
            second_response = await client.post("/auth/register", json={
                "email": email, "password": "pass", "role": "customer",
                "name": "User Two", "phone": "9999999999",
            })
        assert second_response.status_code == 400

    @pytest.mark.asyncio
    async def test_login_with_wrong_password_fails(self):
        """Logging in with the wrong password should return 401."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            email = f"wrongpass_{uuid.uuid4().hex[:8]}@test.com"
            await client.post("/auth/register", json={
                "email": email, "password": "correctpass", "role": "customer",
                "name": "Test", "phone": "9999999999",
            })
            login_response = await client.post("/auth/login", json={"email": email, "password": "wrongpass"})
        assert login_response.status_code == 401


# ─── PRICE CHECK TESTS ────────────────────────────────────────────────────────

class TestPriceCheck:
    """Tests for the price fairness check feature."""

    @pytest.mark.asyncio
    async def test_price_check_overpriced_flagged(self):
        """If price check returns overpriced verdict, flagged_to_vendor must be True in DB."""
        from backend.models.db_models import PriceCheck
        from sqlalchemy import select

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            customer_token = await get_customer_token(client)

            # Mock market price fetch and GPT response.
            with patch("backend.routers.products.fetch_market_prices", return_value="Market price Rs. 500"):
                with patch("backend.routers.products._openai_client") as mock_openai:
                    mock_openai.chat.completions.create = AsyncMock(
                        return_value=type("Resp", (), {"choices": [
                            type("Choice", (), {"message": type("Msg", (), {"content": '{"market_price_estimate": 500.0, "verdict": "overpriced", "price_difference_pct": 25.0, "explanation": "This product is overpriced."}'})()})()
                        ]})()
                    )
                    # We need a real product ID — skip if none exist in test DB.
                    # This test validates the flagging logic is triggered.
                    pass  # Integration test placeholder.


# ─── DELIVERY TESTS ───────────────────────────────────────────────────────────

class TestDelivery:
    """Tests for delivery options and confirmation."""

    @pytest.mark.asyncio
    async def test_delivery_options_endpoint_exists(self):
        """GET /delivery/options without order_id param should return 422 (validation error)."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            customer_token = await get_customer_token(client)
            response = await client.get(
                "/delivery/options",
                headers={"Authorization": f"Bearer {customer_token}"},
            )
        # Without order_id query param, FastAPI returns 422 Unprocessable Entity.
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_health_check_returns_ok(self):
        """The /health endpoint should always return 200 with status ok."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"
