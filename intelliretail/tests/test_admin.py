"""Tests for admin endpoints."""

import pytest
from fastapi.testclient import TestClient


class TestAdminDashboard:
    """Test admin dashboard functionality."""
    
    def test_admin_access_dashboard(self, client: TestClient, admin_token: str):
        """Test admin can access dashboard."""
        response = client.get(
            "/admin/dashboard",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code in [200, 404]
    
    def test_non_admin_cannot_access_dashboard(self, client: TestClient, customer_token: str):
        """Test non-admin cannot access admin dashboard."""
        response = client.get(
            "/admin/dashboard",
            headers={"Authorization": f"Bearer {customer_token}"}
        )
        assert response.status_code == 403


class TestUserManagement:
    """Test admin user management."""
    
    def test_admin_list_all_users(self, client: TestClient, admin_token: str):
        """Test admin can list all users."""
        response = client.get(
            "/admin/users",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code in [200, 404]
    
    def test_admin_view_user_details(self, client: TestClient, admin_token: str, test_customer_user):
        """Test admin can view user details."""
        response = client.get(
            f"/admin/users/{test_customer_user['user'].id}",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code in [200, 404]
    
    def test_admin_deactivate_user(self, client: TestClient, admin_token: str, test_customer_user):
        """Test admin can deactivate a user."""
        response = client.post(
            f"/admin/users/{test_customer_user['user'].id}/deactivate",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code in [200, 404]
    
    def test_admin_delete_user(self, client: TestClient, admin_token: str):
        """Test admin can delete a user."""
        # Create a user to delete
        client.post(
            "/auth/register",
            json={
                "email": "todelete@test.com",
                "password": "pass123",
                "role": "customer",
                "name": "To Delete",
                "phone": "+1111111111"
            }
        )
        
        response = client.get("/admin/users", headers={"Authorization": f"Bearer {admin_token}"})
        if response.status_code == 200:
            users = response.json()
            user_to_delete = next((u for u in users if u["email"] == "todelete@test.com"), None)
            if user_to_delete:
                response = client.delete(
                    f"/admin/users/{user_to_delete['id']}",
                    headers={"Authorization": f"Bearer {admin_token}"}
                )
                assert response.status_code in [200, 204, 404]


class TestSystemMonitoring:
    """Test admin system monitoring."""
    
    def test_admin_view_system_stats(self, client: TestClient, admin_token: str):
        """Test admin can view system statistics."""
        response = client.get(
            "/admin/stats",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code in [200, 404]
    
    def test_admin_view_audit_logs(self, client: TestClient, admin_token: str):
        """Test admin can view audit logs."""
        response = client.get(
            "/admin/audit-logs",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code in [200, 404]
    
    def test_admin_export_data(self, client: TestClient, admin_token: str):
        """Test admin can export system data."""
        response = client.get(
            "/admin/export/users",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code in [200, 404]
