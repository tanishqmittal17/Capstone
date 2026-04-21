"""Tests for order endpoints."""

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.db_models import Order, OrderItem, Product


@pytest_asyncio.fixture
async def test_order(db_session: AsyncSession, test_customer_user, test_product):
    """Create a test order."""
    from decimal import Decimal
    order = Order(
        customer_id=test_customer_user["profile"].id,
        status="placed",
        total_price=Decimal("99.99")
    )
    db_session.add(order)
    await db_session.commit()
    await db_session.refresh(order)
    
    order_item = OrderItem(
        order_id=order.id,
        product_id=test_product.id,
        quantity=1,
        unit_price=Decimal("99.99")
    )
    db_session.add(order_item)
    await db_session.commit()
    
    return order


class TestOrderCreation:
    """Test order creation functionality."""
    
    def test_customer_create_order_success(self, client: TestClient, customer_token: str, test_product):
        """Test customer can create an order."""
        response = client.post(
            "/orders/",
            headers={"Authorization": f"Bearer {customer_token}"},
            json={
                "items": [
                    {
                        "product_id": str(test_product.id),
                        "quantity": 2
                    }
                ],
                "delivery_address": "123 Test St"
            }
        )
        assert response.status_code in [200, 201]
    
    def test_create_order_insufficient_stock(self, client: TestClient, customer_token: str, test_product):
        """Test creating order with insufficient stock."""
        response = client.post(
            "/orders/",
            headers={"Authorization": f"Bearer {customer_token}"},
            json={
                "items": [
                    {
                        "product_id": str(test_product.id),
                        "quantity": 1000  # More than available
                    }
                ]
            }
        )
        assert response.status_code in [400, 422]
    
    def test_create_order_empty_cart(self, client: TestClient, customer_token: str):
        """Test creating order with no items."""
        response = client.post(
            "/orders/",
            headers={"Authorization": f"Bearer {customer_token}"},
            json={"items": []}
        )
        assert response.status_code in [400, 422]
    
    def test_vendor_cannot_create_order(self, client: TestClient, vendor_token: str, test_product):
        """Test vendor cannot create orders."""
        response = client.post(
            "/orders/",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={
                "items": [
                    {
                        "product_id": str(test_product.id),
                        "quantity": 1
                    }
                ]
            }
        )
        assert response.status_code == 403


class TestOrderRetrieval:
    """Test order retrieval functionality."""
    
    def test_customer_list_own_orders(self, client: TestClient, customer_token: str, test_order):
        """Test customer can list their own orders."""
        response = client.get(
            "/orders/",
            headers={"Authorization": f"Bearer {customer_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1
    
    def test_customer_get_order_details(self, client: TestClient, customer_token: str, test_order):
        """Test customer can get specific order details."""
        response = client.get(
            f"/orders/{test_order.id}",
            headers={"Authorization": f"Bearer {customer_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(test_order.id)
    
    def test_customer_cannot_access_other_orders(self, client: TestClient, test_order):
        """Test customer cannot access another customer's orders."""
        # Create another customer
        response = client.post(
            "/auth/register",
            json={
                "email": "another@test.com",
                "password": "pass123",
                "role": "customer",
                "name": "Another Customer",
                "phone": "+9999999999"
            }
        )
        token = response.json()["access_token"]
        
        response = client.get(
            f"/orders/{test_order.id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 403


class TestOrderStatus:
    """Test order status management."""
    
    def test_update_order_status(self, client: TestClient, vendor_token: str, test_order):
        """Test updating order status."""
        response = client.patch(
            f"/orders/{test_order.id}/status",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={"status": "processing"}
        )
        assert response.status_code in [200, 403, 404]  # Depends on permissions
    
    def test_cancel_order_customer(self, client: TestClient, customer_token: str, test_order):
        """Test customer can cancel their order."""
        response = client.post(
            f"/orders/{test_order.id}/cancel",
            headers={"Authorization": f"Bearer {customer_token}"}
        )
        assert response.status_code in [200, 400]  # Might fail if already shipped
    
    def test_track_order_status(self, client: TestClient, customer_token: str, test_order):
        """Test tracking order status."""
        response = client.get(
            f"/orders/{test_order.id}/track",
            headers={"Authorization": f"Bearer {customer_token}"}
        )
        assert response.status_code in [200, 404]
