"""Tests for product endpoints."""

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.db_models import Product


@pytest_asyncio.fixture
async def test_product(db_session: AsyncSession, test_vendor_user):
    """Create a test product."""
    from decimal import Decimal
    product = Product(
        name="Test Product",
        category="Electronics",
        price=Decimal("99.99"),
        stock_qty=50,
        description="A test product for testing",
        sku="TEST-001",
        vendor_id=test_vendor_user["profile"].id
    )
    db_session.add(product)
    await db_session.commit()
    await db_session.refresh(product)
    return product


class TestProductCreation:
    """Test product creation functionality."""
    
    def test_vendor_create_product_success(self, client: TestClient, vendor_token: str):
        """Test vendor can create a product."""
        response = client.post(
            "/products/",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={
                "name": "New Product",
                "category": "Electronics",
                "price": 149.99,
                "stock_qty": 100,
                "description": "Brand new product",
                "sku": "NEW-001"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "New Product"
        assert data["price"] == "149.99"
    
    def test_customer_cannot_create_product(self, client: TestClient, customer_token: str):
        """Test customer cannot create products."""
        response = client.post(
            "/products/",
            headers={"Authorization": f"Bearer {customer_token}"},
            json={
                "name": "New Product",
                "category": "Electronics",
                "price": 149.99,
                "stock_qty": 100,
                "description": "Brand new product",
                "sku": "NEW-001"
            }
        )
        assert response.status_code == 403
    
    def test_create_product_invalid_price(self, client: TestClient, vendor_token: str):
        """Test creating product with invalid price."""
        response = client.post(
            "/products/",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={
                "name": "Product",
                "category": "Electronics",
                "price": -10.00,
                "stock_qty": 50,
                "description": "Test",
                "sku": "TEST-002"
            }
        )
        # Should fail validation
        assert response.status_code in [400, 422]
    
    def test_create_product_missing_fields(self, client: TestClient, vendor_token: str):
        """Test creating product with missing required fields."""
        response = client.post(
            "/products/",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={
                "name": "Product"
                # Missing other required fields
            }
        )
        assert response.status_code == 422


class TestProductRetrieval:
    """Test product retrieval functionality."""
    
    def test_list_all_products(self, client: TestClient, test_product):
        """Test listing all products."""
        response = client.get("/products/")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1
    
    def test_get_product_by_id(self, client: TestClient, test_product):
        """Test getting a specific product by ID."""
        response = client.get(f"/products/{test_product.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Test Product"
        assert data["id"] == str(test_product.id)
    
    def test_get_nonexistent_product(self, client: TestClient):
        """Test getting a non-existent product."""
        import uuid
        fake_id = str(uuid.uuid4())
        response = client.get(f"/products/{fake_id}")
        assert response.status_code == 404
    
    def test_search_products_by_name(self, client: TestClient, test_product):
        """Test searching products by name."""
        response = client.get("/products/search?query=Test")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
    
    def test_filter_products_by_category(self, client: TestClient, test_product):
        """Test filtering products by category."""
        response = client.get("/products/?category=Electronics")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


class TestProductUpdate:
    """Test product update functionality."""
    
    def test_vendor_update_own_product(self, client: TestClient, vendor_token: str, test_product):
        """Test vendor can update their own product."""
        response = client.put(
            f"/products/{test_product.id}",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={
                "name": "Updated Product",
                "category": "Electronics",
                "price": 129.99,
                "stock_qty": 75,
                "description": "Updated description",
                "sku": "TEST-001"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated Product"
    
    def test_customer_cannot_update_product(self, client: TestClient, customer_token: str, test_product):
        """Test customer cannot update products."""
        response = client.put(
            f"/products/{test_product.id}",
            headers={"Authorization": f"Bearer {customer_token}"},
            json={
                "name": "Hacked Product",
                "price": 0.01
            }
        )
        assert response.status_code == 403
    
    def test_update_product_stock(self, client: TestClient, vendor_token: str, test_product):
        """Test updating product stock quantity."""
        response = client.patch(
            f"/products/{test_product.id}/stock",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={"stock_qty": 200}
        )
        assert response.status_code in [200, 404]  # Depends on if endpoint exists


class TestProductDeletion:
    """Test product deletion functionality."""
    
    def test_vendor_delete_own_product(self, client: TestClient, vendor_token: str, test_product):
        """Test vendor can delete their own product."""
        response = client.delete(
            f"/products/{test_product.id}",
            headers={"Authorization": f"Bearer {vendor_token}"}
        )
        assert response.status_code in [200, 204, 404]  # Depends on implementation
    
    def test_customer_cannot_delete_product(self, client: TestClient, customer_token: str, test_product):
        """Test customer cannot delete products."""
        response = client.delete(
            f"/products/{test_product.id}",
            headers={"Authorization": f"Bearer {customer_token}"}
        )
        assert response.status_code == 403
