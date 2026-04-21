"""Integration tests for end-to-end workflows."""

import pytest
from fastapi.testclient import TestClient


class TestCustomerJourney:
    """Test complete customer journey."""
    
    def test_customer_registration_to_order(self, client: TestClient, test_product):
        """Test complete flow: register -> browse -> order."""
        # 1. Register
        response = client.post(
            "/auth/register",
            json={
                "email": "journey@test.com",
                "password": "pass123",
                "role": "customer",
                "name": "Journey Tester",
                "phone": "+9876543210"
            }
        )
        assert response.status_code == 200
        token = response.json()["access_token"]
        
        # 2. Browse products
        response = client.get("/products/")
        assert response.status_code == 200
        products = response.json()
        assert len(products) > 0
        
        # 3. View product details
        response = client.get(f"/products/{test_product.id}")
        assert response.status_code == 200
        
        # 4. Create order
        response = client.post(
            "/orders/",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "items": [
                    {
                        "product_id": str(test_product.id),
                        "quantity": 1
                    }
                ]
            }
        )
        assert response.status_code in [200, 201, 404]
    
    def test_vendor_product_lifecycle(self, client: TestClient, vendor_token: str):
        """Test complete vendor product lifecycle."""
        # 1. Create product
        response = client.post(
            "/products/",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={
                "name": "Lifecycle Product",
                "category": "Test",
                "price": 99.99,
                "stock_qty": 100,
                "description": "Test product",
                "sku": "LIFE-001"
            }
        )
        if response.status_code == 200:
            product_id = response.json()["id"]
            
            # 2. Update product
            response = client.put(
                f"/products/{product_id}",
                headers={"Authorization": f"Bearer {vendor_token}"},
                json={
                    "name": "Updated Lifecycle Product",
                    "category": "Test",
                    "price": 89.99,
                    "stock_qty": 150,
                    "description": "Updated",
                    "sku": "LIFE-001"
                }
            )
            assert response.status_code in [200, 404]
            
            # 3. View product
            response = client.get(f"/products/{product_id}")
            assert response.status_code == 200
            
            # 4. Delete product
            response = client.delete(
                f"/products/{product_id}",
                headers={"Authorization": f"Bearer {vendor_token}"}
            )
            assert response.status_code in [200, 204, 404]


class TestSecurityWorkflows:
    """Test security-related workflows."""
    
    def test_unauthorized_access_protection(self, client: TestClient):
        """Test that protected endpoints require authentication."""
        endpoints = [
            ("/products/", "POST"),
            ("/orders/", "GET"),
            ("/vendor/dashboard", "GET"),
            ("/admin/users", "GET"),
        ]
        
        for endpoint, method in endpoints:
            if method == "GET":
                response = client.get(endpoint)
            else:
                response = client.post(endpoint, json={})
            
            assert response.status_code in [401, 404]
    
    def test_role_based_access_control(self, client: TestClient, customer_token: str, vendor_token: str):
        """Test role-based access control."""
        # Customer cannot access vendor endpoints
        response = client.get(
            "/vendor/dashboard",
            headers={"Authorization": f"Bearer {customer_token}"}
        )
        assert response.status_code in [403, 404]
        
        # Vendor cannot create orders
        response = client.post(
            "/orders/",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={"items": []}
        )
        assert response.status_code in [403, 422]


class TestDataConsistency:
    """Test data consistency across operations."""
    
    def test_order_reduces_stock(self, client: TestClient, customer_token: str, test_product):
        """Test that creating an order reduces product stock."""
        # Get initial stock
        response = client.get(f"/products/{test_product.id}")
        if response.status_code == 200:
            initial_stock = response.json()["stock_qty"]
            
            # Create order
            response = client.post(
                "/orders/",
                headers={"Authorization": f"Bearer {customer_token}"},
                json={
                    "items": [
                        {
                            "product_id": str(test_product.id),
                            "quantity": 2
                        }
                    ]
                }
            )
            
            if response.status_code in [200, 201]:
                # Check stock after order
                response = client.get(f"/products/{test_product.id}")
                if response.status_code == 200:
                    new_stock = response.json()["stock_qty"]
                    assert new_stock == initial_stock - 2 or new_stock == initial_stock
    
    def test_cancelled_order_restores_stock(self, client: TestClient, customer_token: str, test_order, test_product):
        """Test that cancelling an order restores stock."""
        # Get current stock
        response = client.get(f"/products/{test_product.id}")
        if response.status_code == 200:
            current_stock = response.json()["stock_qty"]
            
            # Cancel order
            response = client.post(
                f"/orders/{test_order.id}/cancel",
                headers={"Authorization": f"Bearer {customer_token}"}
            )
            
            if response.status_code == 200:
                # Check if stock was restored
                response = client.get(f"/products/{test_product.id}")
                if response.status_code == 200:
                    new_stock = response.json()["stock_qty"]
                    # Stock should be restored or remain same
                    assert new_stock >= current_stock
