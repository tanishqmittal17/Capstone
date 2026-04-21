"""
This file defines all Pydantic request and response schemas for IntelliRetail's API.
It connects to backend/models/db_models.py for types and is used by all routers.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, EmailStr


# ─── AUTH SCHEMAS ────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    """Data the client sends when logging in."""
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    """Data returned to the client after a successful login."""
    access_token: str
    token_type: str = "bearer"
    role: str
    user_id: str


class RegisterRequest(BaseModel):
    """Data the client sends when creating a new account."""
    email: EmailStr
    password: str
    role: str  # "customer" or "vendor"
    name: str
    phone: str = ""
    store_name: str = ""
    store_id: str = ""


# ─── PRODUCT SCHEMAS ──────────────────────────────────────────────────────────

class ProductOut(BaseModel):
    """A product as returned to the frontend."""
    id: uuid.UUID
    name: str
    category: str
    price: Decimal
    stock_qty: int
    description: str
    sku: str

    model_config = {"from_attributes": True}


class ProductSearchResponse(BaseModel):
    """Search results with a list of products."""
    products: list[ProductOut]
    total: int


# ─── ORDER SCHEMAS ────────────────────────────────────────────────────────────

class OrderItemOut(BaseModel):
    """A single line item in an order."""
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str = ""
    quantity: int
    unit_price: Decimal

    model_config = {"from_attributes": True}


class OrderOut(BaseModel):
    """A summary of one customer order."""
    id: uuid.UUID
    status: str
    total_price: Decimal
    placed_at: datetime

    model_config = {"from_attributes": True}


class TrackingUpdate(BaseModel):
    """A single status update event in the order timeline."""
    time: str
    message: str


class OrderTrackResponse(BaseModel):
    """Full tracking info for a single order."""
    order_id: uuid.UUID
    status: str
    placed_at: datetime
    total_price: Decimal
    items: list[OrderItemOut]
    delivery_type: str
    estimated_delivery: date | None
    tracking_updates: list[TrackingUpdate]


# ─── CHAT SCHEMAS ─────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    """A message sent by the user in the chat interface."""
    message: str
    session_id: str = ""


class ChatResponse(BaseModel):
    """A response from the AI with source info."""
    response: str
    intent: str
    agent_used: str
    source: str = ""


# ─── UPLOAD SCHEMAS ───────────────────────────────────────────────────────────

class UploadResponse(BaseModel):
    """Result of a file upload and AI extraction."""
    upload_type: str
    s3_url: str
    extracted_data: dict[str, Any]


# ─── RATING SCHEMAS ───────────────────────────────────────────────────────────

class RatingCreate(BaseModel):
    """Data the customer sends when rating a product."""
    order_id: uuid.UUID | None = None
    stars: int
    review_text: str


class RatingOut(BaseModel):
    """A saved rating returned after submission."""
    id: uuid.UUID
    stars: int
    sentiment_score: float | None
    created_at: datetime

    model_config = {"from_attributes": True}


# ─── COMPLAINT SCHEMAS ────────────────────────────────────────────────────────

class ComplaintCreate(BaseModel):
    """Data the customer sends when filing a complaint."""
    product_id: uuid.UUID
    order_id: uuid.UUID
    complaint_type: str
    description: str


class ComplaintOut(BaseModel):
    """AI-triaged complaint returned after submission."""
    id: uuid.UUID
    ai_priority: str
    customer_message: str
    status: str

    model_config = {"from_attributes": True}


class ComplaintUpdateRequest(BaseModel):
    """Vendor updates a complaint status and adds a response."""
    status: str
    vendor_response: str


# ─── PRICE CHECK SCHEMAS ──────────────────────────────────────────────────────

class PriceCheckResponse(BaseModel):
    """Result of a price fairness check for the customer."""
    product_name: str
    listed_price: Decimal
    market_price_estimate: float
    verdict: str
    price_difference_pct: float
    explanation: str


# ─── DELIVERY SCHEMAS ─────────────────────────────────────────────────────────

class DeliveryOption(BaseModel):
    """One delivery method with its price and estimated date."""
    delivery_type: str
    description: str
    fee: Decimal
    estimated_date: str
    available: bool = True


class DeliveryOptionsResponse(BaseModel):
    """All delivery options for a given order."""
    order_id: uuid.UUID
    options: list[DeliveryOption]


class DeliveryConfirmRequest(BaseModel):
    """Data sent by customer to confirm a delivery method."""
    order_id: uuid.UUID
    delivery_type: str
    delivery_address: dict[str, Any]
    slot_date: date | None = None
    slot_time: str | None = None


class DeliveryConfirmResponse(BaseModel):
    """Confirmation after delivery choice is saved."""
    delivery_id: uuid.UUID
    message: str
    estimated_delivery: date


# ─── VENDOR SCHEMAS ───────────────────────────────────────────────────────────

class SalesReportRequest(BaseModel):
    """Date range for generating a vendor sales report."""
    period_start: date
    period_end: date


class KpiSummary(BaseModel):
    """Key performance indicators for the sales report."""
    total_revenue: float
    total_orders: int
    avg_order_value: float
    top_product: str


class SalesReportOut(BaseModel):
    """A complete vendor sales report with charts and AI insights."""
    id: uuid.UUID
    period_start: date
    period_end: date
    insights: list[str]
    chart_json: dict[str, Any] | None = None
    kpis: KpiSummary
    top_products: dict | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class BestsellerOut(BaseModel):
    """One product in the vendor bestseller leaderboard."""
    rank: int
    product_id: uuid.UUID
    product_name: str
    units_sold: int
    avg_rating: float
    score: float


class InventoryItemOut(BaseModel):
    """Stock and sales velocity info for one product."""
    product_id: uuid.UUID
    name: str
    category: str
    current_qty: int
    price: float
    sales_last_7_days: int
    days_until_stockout: float | None
    status: str


class StockUpdateRequest(BaseModel):
    """Vendor manually updates stock quantity for a product."""
    new_quantity: int


class DemandForecastItem(BaseModel):
    """One week's demand prediction."""
    week: str
    predicted_units: int


class DemandForecastOut(BaseModel):
    """Full demand forecast for one product."""
    product_id: uuid.UUID
    product_name: str
    forecast: list[DemandForecastItem]
    trend: str
    reorder_recommended: bool
    reorder_quantity: int
    reason: str


class PriceFlagOut(BaseModel):
    """A product flagged as overpriced by a customer price check."""
    product_id: uuid.UUID
    product_name: str
    listed_price: Decimal
    market_estimate: float
    flag_count: int


class DeliveryOpsItem(BaseModel):
    """One delivery order in the vendor's delivery dashboard."""
    delivery_id: uuid.UUID
    order_id: uuid.UUID
    delivery_type: str
    delivery_status: str
    estimated_delivery: date
    delivery_fee: Decimal
