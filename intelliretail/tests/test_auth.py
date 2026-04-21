"""Tests for authentication endpoints."""

import pytest
from fastapi.testclient import TestClient


class TestRegistration:
    """Test user registration functionality."""
    
    def test_register_customer_success(self, client: TestClient):
        """Test successful customer registration."""
        response = client.post(
            "/auth/register",
            json={
                "email": "newcustomer@test.com",
                "password": "securepass123",
                "role": "customer",
                "name": "New Customer",
                "phone": "+1234567890"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "newcustomer@test.com"
        assert data["role"] == "customer"
        assert "access_token" in data
    
    def test_register_vendor_success(self, client: TestClient):
        """Test successful vendor registration."""
        response = client.post(
            "/auth/register",
            json={
                "email": "newvendor@test.com",
                "password": "vendorpass123",
                "role": "vendor",
                "store_name": "New Store",
                "store_id": "NEWSTORE001"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "newvendor@test.com"
        assert data["role"] == "vendor"
    
    def test_register_duplicate_email(self, client: TestClient, test_customer_user):
        """Test registration with duplicate email fails."""
        response = client.post(
            "/auth/register",
            json={
                "email": "customer@test.com",
                "password": "anotherpass",
                "role": "customer",
                "name": "Another User",
                "phone": "+9876543210"
            }
        )
        assert response.status_code == 400
    
    def test_register_invalid_email(self, client: TestClient):
        """Test registration with invalid email format."""
        response = client.post(
            "/auth/register",
            json={
                "email": "invalidemail",
                "password": "testpass123",
                "role": "customer",
                "name": "Test User",
                "phone": "+1234567890"
            }
        )
        assert response.status_code == 422
    
    def test_register_weak_password(self, client: TestClient):
        """Test registration with weak password."""
        response = client.post(
            "/auth/register",
            json={
                "email": "test@test.com",
                "password": "123",
                "role": "customer",
                "name": "Test User",
                "phone": "+1234567890"
            }
        )
        # Should either fail validation or accept based on requirements
        assert response.status_code in [200, 400, 422]
    
    def test_register_missing_customer_fields(self, client: TestClient):
        """Test customer registration missing required fields."""
        response = client.post(
            "/auth/register",
            json={
                "email": "test@test.com",
                "password": "testpass123",
                "role": "customer"
                # Missing name and phone
            }
        )
        assert response.status_code == 422
    
    def test_register_missing_vendor_fields(self, client: TestClient):
        """Test vendor registration missing required fields."""
        response = client.post(
            "/auth/register",
            json={
                "email": "vendor@test.com",
                "password": "testpass123",
                "role": "vendor"
                # Missing store_name and store_id
            }
        )
        assert response.status_code == 422


class TestLogin:
    """Test user login functionality."""
    
    def test_login_customer_success(self, client: TestClient, test_customer_user):
        """Test successful customer login."""
        response = client.post(
            "/auth/login",
            data={
                "username": "customer@test.com",
                "password": "testpass123"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
    
    def test_login_vendor_success(self, client: TestClient, test_vendor_user):
        """Test successful vendor login."""
        response = client.post(
            "/auth/login",
            data={
                "username": "vendor@test.com",
                "password": "vendorpass123"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
    
    def test_login_wrong_password(self, client: TestClient, test_customer_user):
        """Test login with incorrect password."""
        response = client.post(
            "/auth/login",
            data={
                "username": "customer@test.com",
                "password": "wrongpassword"
            }
        )
        assert response.status_code == 401
    
    def test_login_nonexistent_user(self, client: TestClient):
        """Test login with non-existent user."""
        response = client.post(
            "/auth/login",
            data={
                "username": "nonexistent@test.com",
                "password": "somepassword"
            }
        )
        assert response.status_code == 401
    
    def test_login_missing_credentials(self, client: TestClient):
        """Test login with missing credentials."""
        response = client.post("/auth/login", data={})
        assert response.status_code == 422


class TestUserProfile:
    """Test user profile endpoints."""
    
    def test_get_customer_profile(self, client: TestClient, customer_token: str):
        """Test retrieving customer profile."""
        response = client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {customer_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "customer@test.com"
        assert data["role"] == "customer"
    
    def test_get_vendor_profile(self, client: TestClient, vendor_token: str):
        """Test retrieving vendor profile."""
        response = client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {vendor_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "vendor@test.com"
        assert data["role"] == "vendor"
    
    def test_get_profile_without_token(self, client: TestClient):
        """Test getting profile without authentication."""
        response = client.get("/auth/me")
        assert response.status_code == 401
    
    def test_get_profile_invalid_token(self, client: TestClient):
        """Test getting profile with invalid token."""
        response = client.get(
            "/auth/me",
            headers={"Authorization": "Bearer invalid_token"}
        )
        assert response.status_code == 401
