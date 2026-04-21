"""Tests for database models and core functionality."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import create_access_token, get_password_hash, verify_password
from backend.models.db_models import User, CustomerProfile, VendorProfile, Product, Order


class TestPasswordHashing:
    """Test password hashing and verification."""
    
    def test_password_hash_generation(self):
        """Test password can be hashed."""
        password = "testpassword123"
        hashed = get_password_hash(password)
        assert hashed != password
        assert len(hashed) > 0
    
    def test_password_verification_correct(self):
        """Test correct password verification."""
        password = "testpassword123"
        hashed = get_password_hash(password)
        assert verify_password(password, hashed) is True
    
    def test_password_verification_incorrect(self):
        """Test incorrect password verification."""
        password = "testpassword123"
        hashed = get_password_hash(password)
        assert verify_password("wrongpassword", hashed) is False
    
    def test_same_password_different_hashes(self):
        """Test same password generates different hashes (salt)."""
        password = "testpassword123"
        hash1 = get_password_hash(password)
        hash2 = get_password_hash(password)
        assert hash1 != hash2


class TestJWTTokens:
    """Test JWT token generation and validation."""
    
    def test_create_access_token(self):
        """Test access token creation."""
        data = {"sub": "test@example.com", "role": "customer"}
        token = create_access_token(data)
        assert isinstance(token, str)
        assert len(token) > 0
    
    def test_token_contains_claims(self):
        """Test token contains correct claims."""
        from jose import jwt
        from backend.core.config import settings
        
        data = {"sub": "test@example.com", "role": "customer"}
        token = create_access_token(data)
        decoded = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        assert decoded["sub"] == "test@example.com"
        assert decoded["role"] == "customer"


@pytest.mark.asyncio
class TestDatabaseModels:
    """Test database model operations."""
    
    async def test_create_user(self, db_session: AsyncSession):
        """Test creating a user in database."""
        user = User(
            email="dbtest@test.com",
            password_hash=get_password_hash("password"),
            role="customer"
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        
        assert user.id is not None
        assert user.email == "dbtest@test.com"
    
    async def test_create_customer_profile(self, db_session: AsyncSession):
        """Test creating customer profile."""
        user = User(
            email="customer@db.com",
            password_hash=get_password_hash("password"),
            role="customer"
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        
        profile = CustomerProfile(
            user_id=user.id,
            name="Test Customer",
            phone="+1234567890",
            loyalty_points=0,
            loyalty_tier="bronze"
        )
        db_session.add(profile)
        await db_session.commit()
        await db_session.refresh(profile)
        
        assert profile.id is not None
        assert profile.name == "Test Customer"
    
    async def test_create_vendor_profile(self, db_session: AsyncSession):
        """Test creating vendor profile."""
        user = User(
            email="vendor@db.com",
            password_hash=get_password_hash("password"),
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
        
        assert profile.id is not None
        assert profile.store_name == "Test Store"
    
    async def test_create_product(self, db_session: AsyncSession, test_vendor_user):
        """Test creating a product."""
        from decimal import Decimal
        product = Product(
            name="DB Test Product",
            category="Test",
            price=Decimal("50.00"),
            stock_qty=100,
            description="A test product",
            sku="TEST-DB-001",
            vendor_id=test_vendor_user["profile"].id
        )
        db_session.add(product)
        await db_session.commit()
        await db_session.refresh(product)
        
        assert product.id is not None
        assert product.name == "DB Test Product"
    
    async def test_create_order(self, db_session: AsyncSession, test_customer_user):
        """Test creating an order."""
        from decimal import Decimal
        order = Order(
            customer_id=test_customer_user["profile"].id,
            status="placed",
            total_price=Decimal("100.00")
        )
        db_session.add(order)
        await db_session.commit()
        await db_session.refresh(order)
        
        assert order.id is not None
        assert order.status == "placed"


class TestValidation:
    """Test input validation."""
    
    def test_valid_email_format(self):
        """Test email validation."""
        from pydantic import EmailStr, ValidationError
        from pydantic import BaseModel
        
        class TestModel(BaseModel):
            email: EmailStr
        
        # Valid email
        model = TestModel(email="test@example.com")
        assert model.email == "test@example.com"
        
        # Invalid email
        with pytest.raises(ValidationError):
            TestModel(email="invalid-email")
    
    def test_price_validation(self):
        """Test price must be positive."""
        from decimal import Decimal
        from pydantic import BaseModel, Field
        
        class ProductModel(BaseModel):
            price: Decimal = Field(gt=0)
        
        # Valid price
        product = ProductModel(price=Decimal("10.99"))
        assert product.price == Decimal("10.99")
        
        # Invalid price
        with pytest.raises(Exception):
            ProductModel(price=Decimal("-5.00"))
