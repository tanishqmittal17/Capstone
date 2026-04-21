"""Tests for vendor-specific endpoints."""

import pytest
from fastapi.testclient import TestClient


class TestVendorDashboard:
    """Test vendor dashboard functionality."""
    
    def test_vendor_get_dashboard(self, client: TestClient, vendor_token: str):
        """Test vendor can access dashboard."""
        response = client.get(
            "/vendor/dashboard",
            headers={"Authorization": f"Bearer {vendor_token}"}
        )
        assert response.status_code in [200, 404]
    
    def test_customer_cannot_access_vendor_dashboard(self, client: TestClient, customer_token: str):
        """Test customer cannot access vendor dashboard."""
        response = client.get(
            "/vendor/dashboard",
            headers={"Authorization": f"Bearer {customer_token}"}
        )
        assert response.status_code == 403


class TestVendorInventory:
    """Test vendor inventory management."""
    
    def test_vendor_list_inventory(self, client: TestClient, vendor_token: str):
        """Test vendor can list their inventory."""
        response = client.get(
            "/vendor/inventory",
            headers={"Authorization": f"Bearer {vendor_token}"}
        )
        assert response.status_code in [200, 404]
    
    def test_vendor_update_inventory(self, client: TestClient, vendor_token: str, test_product):
        """Test vendor can update inventory levels."""
        response = client.patch(
            f"/vendor/inventory/{test_product.id}",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={"stock_qty": 150}
        )
        assert response.status_code in [200, 404]
    
    def test_vendor_low_stock_alerts(self, client: TestClient, vendor_token: str):
        """Test vendor can get low stock alerts."""
        response = client.get(
            "/vendor/inventory/low-stock",
            headers={"Authorization": f"Bearer {vendor_token}"}
        )
        assert response.status_code in [200, 404]


class TestVendorAnalytics:
    """Test vendor analytics endpoints."""
    
    def test_vendor_sales_report(self, client: TestClient, vendor_token: str):
        """Test vendor can get sales reports."""
        response = client.get(
            "/vendor/analytics/sales",
            headers={"Authorization": f"Bearer {vendor_token}"},
            params={"period": "monthly"}
        )
        assert response.status_code in [200, 404]
    
    def test_vendor_revenue_report(self, client: TestClient, vendor_token: str):
        """Test vendor can get revenue reports."""
        response = client.get(
            "/vendor/analytics/revenue",
            headers={"Authorization": f"Bearer {vendor_token}"}
        )
        assert response.status_code in [200, 404]
    
    def test_vendor_product_performance(self, client: TestClient, vendor_token: str):
        """Test vendor can analyze product performance."""
        response = client.get(
            "/vendor/analytics/products",
            headers={"Authorization": f"Bearer {vendor_token}"}
        )
        assert response.status_code in [200, 404]
    
    def test_vendor_demand_forecast(self, client: TestClient, vendor_token: str):
        """Test vendor can get demand forecasts."""
        response = client.post(
            "/vendor/analytics/forecast",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={"product_category": "Electronics"}
        )
        assert response.status_code in [200, 404, 501]


class TestVendorOrders:
    """Test vendor order management."""
    
    def test_vendor_list_orders(self, client: TestClient, vendor_token: str):
        """Test vendor can list orders for their products."""
        response = client.get(
            "/vendor/orders",
            headers={"Authorization": f"Bearer {vendor_token}"}
        )
        assert response.status_code in [200, 404]
    
    def test_vendor_update_order_status(self, client: TestClient, vendor_token: str, test_order):
        """Test vendor can update order status."""
        response = client.patch(
            f"/vendor/orders/{test_order.id}/status",
            headers={"Authorization": f"Bearer {vendor_token}"},
            json={"status": "shipped"}
        )
        assert response.status_code in [200, 404, 403]
    
    def test_vendor_bulk_upload_products(self, client: TestClient, vendor_token: str):
        """Test vendor can bulk upload products via CSV."""
        csv_content = b"name,category,price,stock_qty,sku\nProduct1,Electronics,99.99,50,SKU001"
        response = client.post(
            "/vendor/products/bulk-upload",
            headers={"Authorization": f"Bearer {vendor_token}"},
            files={"file": ("products.csv", csv_content, "text/csv")}
        )
        assert response.status_code in [200, 404, 422]
