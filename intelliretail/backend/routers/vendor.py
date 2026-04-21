import csv
import io
import json
import uuid
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from groq import AsyncGroq
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.report_agent import ReportAgent
from backend.agents.sql_agent import SqlAgent
from backend.core.auth import require_vendor
from backend.core.config import settings
from backend.core.database import get_db_session
from backend.models.db_models import (
    DeliveryOrder, InventoryAlert, Order, OrderItem,
    PriceCheck, Product, ProductComplaint, ProductRating,
    SalesReport, VendorProfile,
)
from backend.models.schemas import (
    BestsellerOut, ComplaintOut, ComplaintUpdateRequest,
    DeliveryOpsItem, DemandForecastOut, InventoryItemOut,
    KpiSummary, PriceFlagOut, SalesReportOut, SalesReportRequest,
)
from backend.prompts.prompts import DEMAND_FORECAST_PROMPT

router = APIRouter()
_groq_client = AsyncGroq(api_key=settings.groq_api_key)
_report_agent = ReportAgent()
_sql_agent = SqlAgent()


# Look up the vendor profile for the logged-in user.
async def get_vendor_profile(user_id: uuid.UUID, db_session: AsyncSession) -> VendorProfile:
    """Return the VendorProfile for this user, or raise 404."""
    result = await db_session.execute(
        select(VendorProfile).where(VendorProfile.user_id == user_id)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=404, detail="Vendor profile not found")
    return profile


# Create orders from uploaded invoice data and update inventory
async def process_invoice_sales(
    vendor_profile: VendorProfile,
    products_data: list[dict],
    period_end: date,
    db_session: AsyncSession,
) -> None:
    """
    Create Order and OrderItem records from uploaded invoice products.
    Update inventory and create alerts if stock is low.
    
    products_data: [{"name": str, "units": int, "revenue": float}, ...]
    """
    from backend.models.db_models import CustomerProfile, User
    
    # Get or create a dummy customer for invoice orders
    dummy_customer_result = await db_session.execute(
        select(User).where(User.email == "invoice_orders@system.local")
    )
    dummy_user = dummy_customer_result.scalar_one_or_none()
    
    if not dummy_user:
        from backend.core.auth import hash_password
        dummy_user = User(
            id=uuid.uuid4(),
            email="invoice_orders@system.local",
            password_hash=hash_password("system_only"),
            role="customer",
        )
        db_session.add(dummy_user)
        await db_session.flush()
        
        dummy_customer = CustomerProfile(
            id=uuid.uuid4(),
            user_id=dummy_user.id,
            full_name="Invoice System",
            phone="0000000000",
        )
        db_session.add(dummy_customer)
        await db_session.flush()
    else:
        customer_result = await db_session.execute(
            select(CustomerProfile).where(CustomerProfile.user_id == dummy_user.id)
        )
        dummy_customer = customer_result.scalar_one_or_none()
        # If user exists but no CustomerProfile, create one
        if not dummy_customer:
            dummy_customer = CustomerProfile(
                id=uuid.uuid4(),
                user_id=dummy_user.id,
                full_name="Invoice System",
                phone="0000000000",
            )
            db_session.add(dummy_customer)
            await db_session.flush()
    
    # Process each product in the invoice
    for product_info in products_data:
        product_name = product_info.get("name", "").strip()
        units = int(product_info.get("units", 0))
        revenue = float(product_info.get("revenue", 0))
        
        if not product_name or units <= 0:
            continue
        
        # Find matching product: try UUID first, then name match
        product = None
        
        # Strategy 1: Check if product_name is a valid UUID
        try:
            product_uuid = uuid.UUID(product_name)
            product_result = await db_session.execute(
                select(Product).where(
                    Product.id == product_uuid,
                    Product.vendor_id == vendor_profile.id
                )
            )
            product = product_result.scalar_one_or_none()
        except (ValueError, AttributeError):
            # Not a UUID, continue to name search
            pass
        
        # Strategy 2: If not found by UUID, search by exact name (case-insensitive)
        if not product:
            product_result = await db_session.execute(
                select(Product).where(
                    Product.vendor_id == vendor_profile.id,
                    func.lower(Product.name) == product_name.lower()
                ).limit(1)
            )
            product = product_result.scalar_one_or_none()
        
        # Strategy 3: If still not found, try partial match
        if not product:
            product_result = await db_session.execute(
                select(Product).where(
                    Product.vendor_id == vendor_profile.id,
                    func.lower(Product.name).like(f"%{product_name.lower()}%")
                ).limit(1)
            )
            product = product_result.scalar_one_or_none()
        
        if not product:
            # Only create new product if name doesn't look like a UUID
            try:
                uuid.UUID(product_name)
                # It's a UUID but product doesn't exist - skip this entry
                continue
            except (ValueError, AttributeError):
                # Not a UUID - safe to create new product
                unit_price = revenue / units if units > 0 else revenue
                # Generate SKU from product name and timestamp
                import time
                sku_base = ''.join(c.upper() for c in product_name if c.isalnum())[:8]
                sku = f"{sku_base}-{int(time.time() * 1000) % 1000000}"
                
                product = Product(
                    id=uuid.uuid4(),
                    vendor_id=vendor_profile.id,
                    name=product_name,
                    category="General",
                    price=Decimal(str(round(unit_price, 2))),
                    stock_qty=0,  # Will be negative after order
                    description=f"Auto-created from invoice upload",
                    sku=sku,
                )
                db_session.add(product)
                await db_session.flush()
        
        # Create order for this product
        order = Order(
            id=uuid.uuid4(),
            customer_id=dummy_customer.id,
            total_price=Decimal(str(revenue)),
            status="delivered",  # Invoice orders are already completed
            placed_at=period_end,
        )
        db_session.add(order)
        await db_session.flush()
        
        # Create order item
        unit_price = revenue / units if units > 0 else revenue
        order_item = OrderItem(
            id=uuid.uuid4(),
            order_id=order.id,
            product_id=product.id,
            quantity=units,
            unit_price=Decimal(str(round(unit_price, 2))),
        )
        db_session.add(order_item)
        
        # Update inventory - deduct sold quantity
        old_stock = product.stock_qty
        product.stock_qty = max(0, product.stock_qty - units)
        
        # Create alert if stock is low (below 10 units or 20% of original)
        LOW_STOCK_THRESHOLD = 10
        if product.stock_qty < LOW_STOCK_THRESHOLD:
            # Check if alert already exists (no resolved flag in model)
            existing_alert = await db_session.execute(
                select(InventoryAlert).where(
                    InventoryAlert.product_id == product.id,
                    InventoryAlert.alert_type == "low_stock",
                )
            )
            if not existing_alert.scalar_one_or_none():
                alert = InventoryAlert(
                    id=uuid.uuid4(),
                    product_id=product.id,
                    alert_type="low_stock",
                    threshold=LOW_STOCK_THRESHOLD,
                    current_qty=product.stock_qty,
                )
                db_session.add(alert)
    
    await db_session.flush()


# Gather raw sales data from DB for the given vendor and date range.
async def collect_sales_data(
    vendor_profile: VendorProfile,
    period_start: date,
    period_end: date,
    db_session: AsyncSession,
) -> dict:
    """
    Return total_revenue, total_orders, product breakdown, daily trend, and
    the actual date range used (may differ from requested if no data found).

    Key fix: we use DATE(o.placed_at) so the full calendar day is included
    regardless of time-zone or hour.  If the requested range has no orders we
    automatically fall back to the last 90 days so the report is never blank.
    """

    async def _run_query(start: date, end: date) -> tuple:
        """Execute the three SQL queries and return (totals_row, product_rows, daily_rows)."""
        totals = await db_session.execute(text("""
            SELECT COALESCE(SUM(o.total_price), 0)  AS total_revenue,
                   COUNT(DISTINCT o.id)              AS total_orders
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            JOIN products    p  ON p.id = oi.product_id
            WHERE p.vendor_id = :vid
              AND DATE(o.placed_at) BETWEEN :start AND :end
        """), {"vid": vendor_profile.id, "start": start, "end": end})

        prods = await db_session.execute(text("""
            SELECT p.name,
                   SUM(oi.quantity)                  AS units,
                   SUM(oi.quantity * oi.unit_price)  AS revenue
            FROM order_items oi
            JOIN products p ON p.id = oi.product_id
            JOIN orders   o ON o.id = oi.order_id
            WHERE p.vendor_id = :vid
              AND DATE(o.placed_at) BETWEEN :start AND :end
            GROUP BY p.name
            ORDER BY revenue DESC
            LIMIT 10
        """), {"vid": vendor_profile.id, "start": start, "end": end})

        daily = await db_session.execute(text("""
            SELECT DATE(o.placed_at) AS day,
                   COALESCE(SUM(o.total_price), 0) AS revenue,
                   COUNT(DISTINCT o.id)             AS orders
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            JOIN products    p  ON p.id = oi.product_id
            WHERE p.vendor_id = :vid
              AND DATE(o.placed_at) BETWEEN :start AND :end
            GROUP BY DATE(o.placed_at)
            ORDER BY day
        """), {"vid": vendor_profile.id, "start": start, "end": end})

        return totals.fetchone(), prods.fetchall(), daily.fetchall()

    totals_row, product_rows, daily_rows = await _run_query(period_start, period_end)
    actual_start, actual_end = period_start, period_end
    fallback_used = False

    # If no data in the requested range, automatically fall back to the last 90 days.
    if int(totals_row.total_orders or 0) == 0:
        fallback_start = date.today() - timedelta(days=90)
        fallback_end   = date.today()
        totals_row, product_rows, daily_rows = await _run_query(fallback_start, fallback_end)
        actual_start, actual_end = fallback_start, fallback_end
        fallback_used = True

    top_product = product_rows[0].name if product_rows else "N/A"

    return {
        "total_revenue": float(totals_row.total_revenue or 0),
        "total_orders":  int(totals_row.total_orders or 0),
        "top_product":   top_product,
        "products":      [{"name": r.name, "units": int(r.units), "revenue": float(r.revenue)} for r in product_rows],
        "daily_trend":   [{"date": str(r.day), "revenue": float(r.revenue), "orders": int(r.orders)} for r in daily_rows],
        "period_start":  str(actual_start),
        "period_end":    str(actual_end),
        "fallback_used": fallback_used,
    }


# POST /vendor/reports/generate — generate a new AI sales report.
@router.post("/reports/generate", response_model=SalesReportOut)
async def generate_sales_report(
    request: SalesReportRequest,
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> SalesReportOut:
    """Run the AutoGen A2A report agent and save the result to the database."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    sales_data = await collect_sales_data(vendor_profile, request.period_start, request.period_end, db_session)
    
    # Try to generate AI insights via AutoGen - use fallback if it fails
    try:
        report_result = await _report_agent.generate_report(sales_data)
        kpis = report_result["kpis"]
        insights = report_result.get("insights", [])
        chart_json = report_result.get("chart_json", {})
    except Exception as e:
        # If AutoGen fails (timeout, API error, etc), use fallback values
        print(f"AutoGen report generation failed: {e}")
        total_revenue = sales_data.get("total_revenue", 0.0)
        total_orders = sales_data.get("total_orders", 0)
        kpis = {
            "total_revenue": total_revenue,
            "total_orders": total_orders,
            "avg_order_value": total_revenue / total_orders if total_orders else 0,
            "top_product": sales_data.get("top_product", "N/A"),
        }
        insights = [
            "⚠️ AI analysis temporarily unavailable. Manual review recommended.",
            f"Total revenue: ₹{total_revenue:,.2f}",
            f"Total orders: {total_orders}",
        ]
        if total_orders == 0:
            insights.append("💡 No sales found in this period. Try uploading an invoice or wait for customer orders.")
        chart_json = {}

    # Prepend a fallback notice if the date range had no data.
    if sales_data.get("fallback_used"):
        notice = (
            f"No orders found for the requested range. "
            f"Report auto-generated from last 90 days "
            f"({sales_data['period_start']} → {sales_data['period_end']})."
        )
        insights = [f"ℹ️  {notice}"] + insights

    # Use the actual dates returned (may differ if fallback was triggered).
    from datetime import datetime as _dt2
    def _d(s: str) -> date:
        try: return _dt2.strptime(s, "%Y-%m-%d").date()
        except Exception: return date.today()

    actual_start = _d(sales_data.get("period_start", str(request.period_start)))
    actual_end   = _d(sales_data.get("period_end",   str(request.period_end)))

    new_report = SalesReport(
        id=uuid.uuid4(),
        vendor_id=vendor_profile.id,
        period_start=actual_start,
        period_end=actual_end,
        total_revenue=Decimal(str(kpis["total_revenue"])),
        total_orders=kpis["total_orders"],
        top_products={
            "products":    sales_data["products"],
            "daily_trend": sales_data.get("daily_trend", []),
        },
        chart_json=chart_json,
        insights=insights,
    )
    db_session.add(new_report)
    await db_session.commit()
    await db_session.refresh(new_report)

    return SalesReportOut(
        id=new_report.id,
        period_start=new_report.period_start,
        period_end=new_report.period_end,
        insights=new_report.insights,
        chart_json=new_report.chart_json or {},
        kpis=KpiSummary(**kpis),
        top_products=new_report.top_products,
        created_at=new_report.created_at,
    )


# GET /vendor/reports — list past reports for this vendor.
@router.get("/reports", response_model=list[SalesReportOut])
async def list_reports(
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> list[SalesReportOut]:
    """Return all past sales reports for this vendor, newest first."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    result = await db_session.execute(
        select(SalesReport)
        .where(SalesReport.vendor_id == vendor_profile.id)
        .order_by(SalesReport.created_at.desc())
        .limit(20)
    )
    reports = result.scalars().all()
    return [
        SalesReportOut(
            id=r.id,
            period_start=r.period_start,
            period_end=r.period_end,
            insights=r.insights or [],
            chart_json=r.chart_json or {},
            kpis=KpiSummary(
                total_revenue=float(r.total_revenue or 0),
                total_orders=r.total_orders or 0,
                avg_order_value=float(r.total_revenue or 0) / r.total_orders if r.total_orders else 0,
                top_product=(r.top_products or {}).get("products", [{}])[0].get("name", "N/A")
                    if (r.top_products or {}).get("products") else "N/A",
            ),
            top_products=r.top_products,
            created_at=r.created_at,
        )
        for r in reports
    ]


# GET /vendor/bestsellers — top 10 products ranked by score.
@router.get("/bestsellers", response_model=list[BestsellerOut])
async def get_bestsellers(
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> list[BestsellerOut]:
    """Return top 10 products scored by 60% units sold + 40% average rating."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    result = await db_session.execute(text("""
        SELECT p.id, p.name,
               COALESCE(SUM(oi.quantity), 0) AS units_sold,
               COALESCE(AVG(pr.stars), 0) AS avg_rating,
               (0.6 * COALESCE(SUM(oi.quantity), 0)) + (0.4 * COALESCE(AVG(pr.stars), 0) * 20) AS score
        FROM products p
        LEFT JOIN order_items oi ON oi.product_id = p.id
        LEFT JOIN orders o ON o.id = oi.order_id
        LEFT JOIN product_ratings pr ON pr.product_id = p.id
        WHERE p.vendor_id = :vendor_id
        GROUP BY p.id, p.name
        ORDER BY score DESC, units_sold DESC, p.name
        LIMIT 10
    """), {"vendor_id": vendor_profile.id})
    rows = result.fetchall()
    
    return [
        BestsellerOut(
            rank=index + 1,
            product_id=row.id,
            product_name=row.name,
            units_sold=int(row.units_sold),
            avg_rating=round(float(row.avg_rating), 1),
            score=round(float(row.score), 1),
        )
        for index, row in enumerate(rows)
    ]


# GET /vendor/complaints — list complaints for this vendor's products.
@router.get("/complaints", response_model=list[dict])
async def list_vendor_complaints(
    status: str | None = None,
    priority: str | None = None,
    page: int = 1,
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> list[dict]:
    """Return paginated complaints for this vendor's products, with optional filters."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    stmt = (
        select(ProductComplaint, Product)
        .join(Product, Product.id == ProductComplaint.product_id)
        .where(Product.vendor_id == vendor_profile.id)
        .order_by(ProductComplaint.created_at.desc())
    )
    if status:
        stmt = stmt.where(ProductComplaint.status == status)
    if priority:
        stmt = stmt.where(ProductComplaint.ai_priority == priority)
    stmt = stmt.offset((page - 1) * 20).limit(20)
    result = await db_session.execute(stmt)
    rows = result.fetchall()

    return [
        {
            "id": str(complaint.id),
            "product_name": product.name,
            "complaint_type": complaint.complaint_type,
            "description": complaint.description,
            "ai_priority": complaint.ai_priority,
            "ai_suggestion": complaint.ai_suggestion,
            "status": complaint.status,
            "vendor_response": complaint.vendor_response,
            "created_at": str(complaint.created_at),
        }
        for complaint, product in rows
    ]


# PATCH /vendor/complaints/{complaint_id} — update status and add a vendor response.
@router.patch("/complaints/{complaint_id}")
async def update_complaint(
    complaint_id: uuid.UUID,
    request: ComplaintUpdateRequest,
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Update a complaint's status and add the vendor's response message."""
    complaint_result = await db_session.execute(
        select(ProductComplaint).where(ProductComplaint.id == complaint_id)
    )
    complaint = complaint_result.scalar_one_or_none()
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")

    complaint.status = request.status
    complaint.vendor_response = request.vendor_response
    await db_session.commit()
    return {"message": "Complaint updated successfully"}


# POST /vendor/products — create a new product for this vendor
class ProductCreateRequest(BaseModel):
    name: str
    category: str
    price: float
    stock_qty: int
    description: str = ""
    sku: str = ""


@router.post("/products")
async def create_product(
    request: ProductCreateRequest,
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Create a new product for this vendor."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    
    # Generate embedding for the product (fake random vector for now)
    import numpy as np
    vector = np.random.randn(384).astype(float)
    vector = vector / np.linalg.norm(vector)
    embedding = vector.tolist()
    
    new_product = Product(
        id=uuid.uuid4(),
        name=request.name,
        category=request.category,
        price=Decimal(str(request.price)),
        stock_qty=request.stock_qty,
        description=request.description or f"{request.name} - High quality product",
        sku=request.sku or f"SKU-{uuid.uuid4().hex[:8].upper()}",
        vendor_id=vendor_profile.id,
        embedding=embedding,
    )
    db_session.add(new_product)
    await db_session.commit()
    await db_session.refresh(new_product)
    
    return {
        "message": f"Product '{request.name}' created successfully",
        "product_id": str(new_product.id),
    }


# GET /vendor/inventory — stock levels and sales velocity for all products.
@router.get("/inventory", response_model=list[InventoryItemOut])
async def get_inventory(
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> list[InventoryItemOut]:
    """Return all products with stock qty, weekly sales, days until stockout, and status."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    seven_days_ago = date.today() - timedelta(days=7)

    result = await db_session.execute(text("""
        SELECT p.id, p.name, p.category, p.stock_qty, p.price,
               COALESCE(SUM(oi.quantity), 0) AS sales_last_7_days
        FROM products p
        LEFT JOIN order_items oi ON oi.product_id = p.id
        LEFT JOIN orders o ON o.id = oi.order_id AND o.placed_at >= :seven_days_ago
        WHERE p.vendor_id = :vendor_id
        GROUP BY p.id, p.name, p.category, p.stock_qty, p.price
        ORDER BY p.stock_qty ASC
    """), {"vendor_id": vendor_profile.id, "seven_days_ago": seven_days_ago})
    rows = result.fetchall()

    inventory_items = []
    for row in rows:
        daily_sales = row.sales_last_7_days / 7 if row.sales_last_7_days > 0 else 0
        days_until_stockout = round(row.stock_qty / daily_sales, 1) if daily_sales > 0 else None

        if row.stock_qty == 0:
            status = "out_of_stock"
        elif row.stock_qty < 10 or (days_until_stockout and days_until_stockout < 3):
            status = "critical"
        elif row.stock_qty < 30 or (days_until_stockout and days_until_stockout < 7):
            status = "low"
        else:
            status = "ok"

        inventory_items.append(InventoryItemOut(
            product_id=row.id,
            name=row.name,
            category=row.category,
            current_qty=row.stock_qty,
            price=float(row.price),
            sales_last_7_days=int(row.sales_last_7_days),
            days_until_stockout=days_until_stockout,
            status=status,
        ))
    return inventory_items


# GET /vendor/reports/{report_id}/profit-loss — Groq-powered P&L analysis.
@router.get("/reports/{report_id}/profit-loss")
async def get_profit_loss_analysis(
    report_id: uuid.UUID,
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> dict:
    """
    Load a saved report and run a Groq profit/loss analysis on it.
    Returns verdict (profit / loss / break_even), estimated margin,
    top performers, underperformers, and 5 actionable suggestions.
    """
    from backend.prompts.prompts import PROFIT_LOSS_PROMPT

    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    rpt_result = await db_session.execute(
        select(SalesReport)
        .where(SalesReport.id == report_id, SalesReport.vendor_id == vendor_profile.id)
    )
    rpt = rpt_result.scalar_one_or_none()
    if not rpt:
        raise HTTPException(status_code=404, detail="Report not found")

    # Build product breakdown text
    products = (rpt.top_products or {}).get("products", []) if isinstance(rpt.top_products, dict) else []
    product_lines = "\n".join(
        f"  - {p.get('name','?')}: {p.get('units',0)} units, revenue ₹{float(p.get('revenue',0)):,.2f}"
        for p in products[:10]
    ) or "  (no product breakdown available)"

    avg_order = float(rpt.total_revenue) / rpt.total_orders if rpt.total_orders else 0
    notes = (rpt.top_products or {}).get("notes", "") if isinstance(rpt.top_products, dict) else ""

    prompt = PROFIT_LOSS_PROMPT.format(
        period_start=str(rpt.period_start),
        period_end=str(rpt.period_end),
        total_revenue=float(rpt.total_revenue),
        total_orders=rpt.total_orders,
        avg_order_value=round(avg_order, 2),
        top_product=(rpt.top_products or {}).get("products", [{}])[0].get("name", "N/A")
            if products else "N/A",
        product_breakdown=product_lines,
        notes=notes or "None",
    )

    try:
        ai_resp = await _groq_client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
        )
        raw = ai_resp.choices[0].message.content or ""
        s, e = raw.find("{"), raw.rfind("}") + 1
        data = json.loads(raw[s:e])
    except Exception as e:
        print(f"P&L analysis failed (likely rate limit): {e}")
        data = {
            "verdict": "break_even",
            "confidence": "medium",
            "estimated_margin_pct": 15,
            "summary": f"Revenue: ₹{float(rpt.total_revenue):,.2f} over {rpt.total_orders} orders. AI analysis temporarily unavailable.",
            "top_performers": [p.get('name', 'N/A') for p in products[:3]] if products else [],
            "underperformers": [],
            "suggestions": [
                "Focus on high-revenue products",
                "Monitor costs to improve margins",
                "Consider promotions for slow-moving items"
            ],
        }
    return data


# PATCH /vendor/inventory/{product_id}/stock — update stock quantity.
class StockUpdate(BaseModel):
    new_quantity: int


@router.patch("/inventory/{product_id}/stock")
async def update_product_stock(
    product_id: uuid.UUID,
    body: StockUpdate,
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Set new stock quantity for a product owned by this vendor."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    product_result = await db_session.execute(
        select(Product).where(Product.id == product_id, Product.vendor_id == vendor_profile.id)
    )
    product = product_result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    product.stock_qty = body.new_quantity
    await db_session.commit()
    return {"message": f"Stock updated to {body.new_quantity}"}


# POST /vendor/inventory/{product_id}/record-sale — manually record a sale
class SaleRecord(BaseModel):
    quantity: int
    customer_name: str | None = None


@router.post("/inventory/{product_id}/record-sale")
async def record_product_sale(
    product_id: uuid.UUID,
    body: SaleRecord,
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> dict:
    """
    Record a manual sale for a product. This will:
    1. Create an Order and OrderItem
    2. Reduce inventory automatically
    3. Update bestsellers (sale is counted)
    4. Create low-stock alert if needed
    """
    from backend.models.db_models import CustomerProfile, User
    
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    
    # Get product
    product_result = await db_session.execute(
        select(Product).where(Product.id == product_id, Product.vendor_id == vendor_profile.id)
    )
    product = product_result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Check if enough stock
    if product.stock_qty < body.quantity:
        raise HTTPException(
            status_code=400, 
            detail=f"Insufficient stock. Available: {product.stock_qty}, Requested: {body.quantity}"
        )
    
    # Get or create walk-in customer
    walk_in_email = "walkin_customer@system.local"
    customer_user_result = await db_session.execute(
        select(User).where(User.email == walk_in_email)
    )
    customer_user = customer_user_result.scalar_one_or_none()
    
    if not customer_user:
        from backend.core.auth import hash_password
        customer_user = User(
            id=uuid.uuid4(),
            email=walk_in_email,
            password_hash=hash_password("system_only"),
            role="customer",
        )
        db_session.add(customer_user)
        await db_session.flush()
        
        customer_profile = CustomerProfile(
            id=uuid.uuid4(),
            user_id=customer_user.id,
            name=body.customer_name or "Walk-in Customer",
            phone="0000000000",
        )
        db_session.add(customer_profile)
        await db_session.flush()
    else:
        customer_result = await db_session.execute(
            select(CustomerProfile).where(CustomerProfile.user_id == customer_user.id)
        )
        customer_profile = customer_result.scalar_one_or_none()
    
    # Create order
    total_amount = product.price * body.quantity
    order = Order(
        id=uuid.uuid4(),
        customer_id=customer_profile.id,
        total_price=total_amount,
        status="delivered",  # Manual sales are completed
    )
    db_session.add(order)
    await db_session.flush()
    
    # Create order item
    order_item = OrderItem(
        id=uuid.uuid4(),
        order_id=order.id,
        product_id=product.id,
        quantity=body.quantity,
        unit_price=product.price,
    )
    db_session.add(order_item)
    
    # Update inventory
    old_stock = product.stock_qty
    product.stock_qty -= body.quantity
    
    # Create alert if stock is low
    LOW_STOCK_THRESHOLD = 10
    alert_created = False
    if product.stock_qty < LOW_STOCK_THRESHOLD:
        # Check if alert already exists
        existing_alert = await db_session.execute(
            select(InventoryAlert).where(
                InventoryAlert.product_id == product.id,
                InventoryAlert.alert_type == "low_stock"
            )
        )
        if not existing_alert.scalar_one_or_none():
            alert = InventoryAlert(
                id=uuid.uuid4(),
                product_id=product.id,
                alert_type="low_stock",
                threshold=LOW_STOCK_THRESHOLD,
                current_qty=product.stock_qty,
            )
            db_session.add(alert)
            alert_created = True
    
    await db_session.commit()
    
    return {
        "message": f"Sale recorded: {body.quantity} units of {product.name}",
        "order_id": str(order.id),
        "total_amount": float(total_amount),
        "remaining_stock": product.stock_qty,
        "alert_created": alert_created
    }


# GET /vendor/demand/{product_id} — LLM demand forecast for one product.
@router.get("/demand/{product_id}", response_model=DemandForecastOut)
async def get_demand_forecast(
    product_id: uuid.UUID,
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> DemandForecastOut:
    """Forecast demand for the next 4 weeks based on last 8 weeks of sales data."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)

    product_result = await db_session.execute(
        select(Product).where(Product.id == product_id, Product.vendor_id == vendor_profile.id)
    )
    product = product_result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # Get weekly sales for the last 8 weeks.
    weekly_sales_result = await db_session.execute(text("""
        SELECT DATE_TRUNC('week', o.placed_at) AS week_start,
               COALESCE(SUM(oi.quantity), 0) AS units
        FROM order_items oi
        JOIN orders o ON o.id = oi.order_id
        WHERE oi.product_id = :product_id
          AND o.placed_at >= NOW() - INTERVAL '8 weeks'
        GROUP BY week_start ORDER BY week_start
    """), {"product_id": product_id})
    weekly_rows = weekly_sales_result.fetchall()
    weekly_sales_data = [{"week": str(r.week_start)[:10], "units": int(r.units)} for r in weekly_rows]

    filled_prompt = DEMAND_FORECAST_PROMPT.format(weekly_sales=json.dumps(weekly_sales_data))
    try:
        gpt_response = await _groq_client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": filled_prompt}],
            temperature=0.2,
        )
        response_text = gpt_response.choices[0].message.content
        start = response_text.find("{")
        end = response_text.rfind("}") + 1
        forecast_data = json.loads(response_text[start:end])
    except Exception as e:
        print(f"Demand forecast failed (likely rate limit): {e}")
        # Simple fallback based on historical average
        avg_weekly = sum(w['units'] for w in weekly_sales_data) / len(weekly_sales_data) if weekly_sales_data else 0
        forecast_data = {
            "forecast": [{"week": f"Week {i+1}", "predicted_units": int(avg_weekly)} for i in range(4)],
            "trend": "stable",
            "reorder_recommended": avg_weekly > 10,
            "reorder_quantity": int(avg_weekly * 4) if avg_weekly > 10 else 0,
            "reason": f"Based on {len(weekly_sales_data)} weeks average ({avg_weekly:.1f} units/week). AI forecast temporarily unavailable."
        }

    return DemandForecastOut(
        product_id=product_id,
        product_name=product.name,
        forecast=forecast_data.get("forecast", []),
        trend=forecast_data.get("trend", "stable"),
        reorder_recommended=forecast_data.get("reorder_recommended", False),
        reorder_quantity=forecast_data.get("reorder_quantity", 0),
        reason=forecast_data.get("reason", ""),
    )


# GET /vendor/price-flags — products flagged as overpriced by customers.
@router.get("/price-flags", response_model=list[PriceFlagOut])
async def get_price_flags(
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> list[PriceFlagOut]:
    """Return all products with flagged_to_vendor=True, grouped by product."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    result = await db_session.execute(text("""
        SELECT p.id, p.name, p.price,
               AVG(pc.market_price) AS market_estimate,
               COUNT(pc.id) AS flag_count
        FROM price_checks pc
        JOIN products p ON p.id = pc.product_id
        WHERE p.vendor_id = :vendor_id AND pc.flagged_to_vendor = TRUE
        GROUP BY p.id, p.name, p.price
        ORDER BY flag_count DESC
    """), {"vendor_id": vendor_profile.id})
    rows = result.fetchall()
    return [
        PriceFlagOut(
            product_id=row.id,
            product_name=row.name,
            listed_price=Decimal(str(row.price)),
            market_estimate=round(float(row.market_estimate), 2),
            flag_count=int(row.flag_count),
        )
        for row in rows
    ]


# GET /vendor/delivery — today's delivery orders grouped by status.
@router.get("/delivery", response_model=list[DeliveryOpsItem])
async def get_delivery_ops(
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> list[DeliveryOpsItem]:
    """Return today's delivery orders for this vendor's products."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    result = await db_session.execute(text("""
        SELECT d.id, d.order_id, d.delivery_type, d.delivery_status,
               d.estimated_delivery, d.delivery_fee
        FROM delivery_orders d
        JOIN orders o ON o.id = d.order_id
        JOIN order_items oi ON oi.order_id = o.id
        JOIN products p ON p.id = oi.product_id
        WHERE p.vendor_id = :vendor_id
          AND DATE(d.estimated_delivery) = CURRENT_DATE
        GROUP BY d.id, d.order_id, d.delivery_type, d.delivery_status,
                 d.estimated_delivery, d.delivery_fee
        ORDER BY d.delivery_status
    """), {"vendor_id": vendor_profile.id})
    rows = result.fetchall()
    return [
        DeliveryOpsItem(
            delivery_id=row.id,
            order_id=row.order_id,
            delivery_type=row.delivery_type,
            delivery_status=row.delivery_status,
            estimated_delivery=row.estimated_delivery,
            delivery_fee=row.delivery_fee,
        )
        for row in rows
    ]


# ──────────────────────────────────────────────────────────────────────────────
# PRICING CONTROL ENDPOINTS
# ──────────────────────────────────────────────────────────────────────────────


class PriceUpdate(BaseModel):
    new_price: float


# PATCH /vendor/pricing/{product_id} — vendor manually sets a new price.
@router.patch("/pricing/{product_id}")
async def update_product_price(
    product_id: uuid.UUID,
    body: PriceUpdate,
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Update the listed price of a product owned by this vendor."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    product_result = await db_session.execute(
        select(Product).where(Product.id == product_id, Product.vendor_id == vendor_profile.id)
    )
    product = product_result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    product.price = Decimal(str(body.new_price))
    await db_session.commit()
    return {"message": f"Price updated to \u20b9{body.new_price:.2f} for {product.name}"}


# GET /vendor/pricing/{product_id}/suggest — AI recommends a discount percentage.
@router.get("/pricing/{product_id}/suggest")
async def suggest_discount(
    product_id: uuid.UUID,
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> dict:
    """Ask Groq to suggest the best discount % to boost conversions for this product."""
    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    product_result = await db_session.execute(
        select(Product).where(Product.id == product_id, Product.vendor_id == vendor_profile.id)
    )
    product = product_result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # How many units were sold in the last 30 days?
    sales_result = await db_session.execute(text("""
        SELECT COALESCE(SUM(oi.quantity), 0) AS units_30d
        FROM order_items oi
        JOIN orders o ON o.id = oi.order_id
        WHERE oi.product_id = :pid
          AND o.placed_at >= NOW() - INTERVAL '30 days'
    """), {"pid": product_id})
    units_30d = int(sales_result.scalar() or 0)

    prompt = (
        f"Product: {product.name}\n"
        f"Current price: \u20b9{float(product.price):.2f}\n"
        f"Units sold last 30 days: {units_30d}\n"
        f"Category: {product.category}\n\n"
        "Suggest the best discount percentage (0-50%) to maximise conversions "
        "without hurting profitability. Respond ONLY with valid JSON:\n"
        '{"discount_pct": <0-50>, "suggested_price": <number>, "reason": "<one sentence>"}'
    )
    try:
        response = await _groq_client.chat.completions.create(
            model=settings.groq_model_fast,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        raw = response.choices[0].message.content
        suggestion = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
    except Exception as e:
        print(f"Pricing suggestion failed (likely rate limit): {e}")
        # Fallback: 10-15% discount based on sales
        discount = 15 if units_30d < 5 else 10
        suggestion = {
            "discount_pct": discount,
            "suggested_price": round(float(product.price) * (1 - discount/100), 2),
            "reason": f"Based on {units_30d} sales in 30 days. {discount}% discount recommended. AI temporarily unavailable.",
        }
    return {
        "product_id": str(product_id),
        "product_name": product.name,
        "current_price": float(product.price),
        **suggestion,
    }


# ──────────────────────────────────────────────────────────────────────────────
# NATURAL LANGUAGE → SQL QUERY
# ──────────────────────────────────────────────────────────────────────────────


class QueryRequest(BaseModel):
    question: str


@router.post("/query")
async def vendor_text_query(
    body: QueryRequest,
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> dict:
    """
    Convert a plain-English question into SQL, run it against this vendor's data,
    and return an AI-written summary plus the raw rows.

    Guardrails:
    - SqlAgent._is_safe() already blocks INSERT/UPDATE/DELETE/DROP/ALTER/CREATE/TRUNCATE
    - The SQL_GENERATION_PROMPT injects store_id so Groq scopes queries to this vendor
    - Question length is capped at 500 chars
    - Returns a clear error dict (never raises 500) so the UI can display it gracefully
    """
    question = (body.question or "").strip()
    if not question:
        return {"error": "Please enter a question.", "sql_used": "", "summary": "", "raw_data": []}
    if len(question) > 500:
        return {"error": "Question too long (max 500 chars).", "sql_used": "", "summary": "", "raw_data": []}

    # Quick keyword blocklist (extra layer on top of SqlAgent._is_safe)
    _BLOCKLIST = {"insert", "update", "delete", "drop", "alter", "create", "truncate",
                  "grant", "revoke", "exec", "execute", "pg_"}
    ql = question.lower()
    for bad in _BLOCKLIST:
        if bad in ql:
            return {
                "error": f"⛔ Query blocked: keyword '{bad}' is not allowed in read-only mode.",
                "sql_used": "", "summary": "", "raw_data": [],
            }

    vendor_profile = await get_vendor_profile(current_user.id, db_session)
    user_context = {
        "user_id":   str(current_user.id),
        "store_id":  str(vendor_profile.id),
        "user_role": "vendor",
    }

    try:
        result = await _sql_agent.query(question, user_context, db_session)
    except Exception as exc:
        return {
            "error": f"Query execution failed: {str(exc)[:200]}",
            "sql_used": "", "summary": "", "raw_data": [],
        }

    return result


# ──────────────────────────────────────────────────────────────────────────────
# CSV / PDF SALES REPORT UPLOAD
# ──────────────────────────────────────────────────────────────────────────────


# POST /vendor/reports/upload — generate a report from an uploaded CSV file.
@router.post("/reports/upload", response_model=SalesReportOut)
async def upload_sales_report(
    file: UploadFile = File(...),
    current_user=Depends(require_vendor),
    db_session: AsyncSession = Depends(get_db_session),
) -> SalesReportOut:
    """
    Accept ANY invoice / sales CSV regardless of column names.

    Step 1 — Groq AI reads the raw CSV text and extracts structured sales data
             (product names, quantities, revenue per product, date range).
    Step 2 — The structured data is fed to the AutoGen ReportAgent which
             produces 5 bullet insights and a Plotly chart JSON.
    Step 3 — Everything is saved to the sales_reports table.
    """
    vendor_profile = await get_vendor_profile(current_user.id, db_session)

    raw_bytes = await file.read()
    csv_text = raw_bytes.decode("utf-8", errors="ignore").strip()

    # ── Step 0: Inspect column names and data types before anything else ────
    csv_lines = csv_text.splitlines()
    reader_inspect = csv.DictReader(io.StringIO(csv_text))
    all_rows = list(reader_inspect)
    headers = [h.lower().strip() for h in (reader_inspect.fieldnames or [])]

    # Define column-name buckets.
    # ROW_TOTAL_COLS  = columns whose value is already the per-row line total (do NOT multiply by qty)
    # UNIT_PRICE_COLS = per-unit price columns (MUST multiply by qty to get row total)
    ROW_TOTAL_COLS   = {"total_amount", "total", "amount", "subtotal", "net",
                        "gross", "paid", "revenue", "income", "sales", "value", "charges"}
    UNIT_PRICE_COLS  = {"unit_price", "price", "sale_price", "cost"}
    FINANCIAL_COLS   = ROW_TOTAL_COLS | UNIT_PRICE_COLS
    QUANTITY_COLS    = {"quantity", "qty", "units", "count", "volume", "sold"}
    # Extended product-column list: also catches columns by exclusion below
    PRODUCT_COLS     = {"product_name", "product", "item", "item_name", "item_description",
                        "product_description", "product_details", "description", "name",
                        "goods", "service", "services", "product_id", "sku", "particulars",
                        "narration", "details"}
    DATE_COLS        = {"date", "order_date", "invoice_date", "sale_date", "created_at", "day",
                        "bill_date", "transaction_date", "txn_date"}
    # Columns that are definitely NOT products
    NON_PRODUCT_COLS = FINANCIAL_COLS | QUANTITY_COLS | DATE_COLS | {
        "invoice_id", "id", "order_id", "sr", "sr_no", "sr.no", "s.no", "no", "#",
        "phone", "mobile", "email", "address", "customer_name", "customer",
        "client", "buyer", "vendor", "seller", "hsn", "cgst", "sgst", "igst", "tax",
        "tax_rate", "discount", "discount_pct",
    }

    found_row_total  = [h for h in headers if h in ROW_TOTAL_COLS]
    found_unit_price = [h for h in headers if h in UNIT_PRICE_COLS]
    found_financial  = found_row_total + [h for h in found_unit_price if h not in found_row_total]
    found_quantity   = [h for h in headers if h in QUANTITY_COLS]
    found_product    = [h for h in headers if h in PRODUCT_COLS]
    found_date       = [h for h in headers if h in DATE_COLS]

    # If no product column found by name, try by exclusion: any non-numeric text column not in known sets
    if not found_product and all_rows:
        sample_row = {k.lower().strip(): v for k, v in list(all_rows[0].items())}
        for h in headers:
            if h in NON_PRODUCT_COLS or h in found_product:
                continue
            # If the sample value looks like text (not a number / date), it's probably a product
            val = sample_row.get(h, "")
            try:
                float(val)
            except (ValueError, TypeError):
                if val and not any(c.isdigit() for c in val[:3]):
                    found_product.append(h)
                    break  # take first candidate only

    # If no financial column exists at all, raise a descriptive 422 error so the
    # Streamlit UI can show it clearly instead of producing nonsense numbers.
    if not found_financial and not found_quantity:
        sample_csv = (
            "product_name,quantity,unit_price,revenue,date\n"
            "Bluetooth Speaker,3,1299.00,3897.00,2026-04-10\n"
            "Air Fryer,2,2499.00,4998.00,2026-04-11\n"
        )
        raise HTTPException(
            status_code=422,
            detail=(
                f"Your CSV has columns: {', '.join(headers)}. "
                "None of them look like revenue, price, or quantity data. "
                "Please upload a CSV that contains at least one of: "
                "revenue / amount / total / price / unit_price / quantity / qty. "
                f"Sample format:\n{sample_csv}"
            ),
        )

    # ── Step 1: Groq reads the CSV knowing exactly which columns contain money ─
    csv_preview = "\n".join(csv_lines[:60])
    col_summary = (
        f"Row-total columns (already include qty — use directly, DO NOT multiply): {found_row_total or 'none'}.\n"
        f"Unit-price columns (must multiply by quantity to get row total): {found_unit_price or 'none'}.\n"
        f"Quantity columns:  {found_quantity  or 'none'}.\n"
        f"Product columns:   {found_product   or 'none'}.\n"
        f"Date columns:      {found_date      or 'none'}."
    )

    extraction_prompt = f"""You are a sales data extraction assistant.
Below is a CSV invoice/sales file. I have already identified column types:
{col_summary}

CSV content (first 60 rows):
---
{csv_preview}
---

CRITICAL RULES:
1. total_revenue: use the FIRST row-total column listed above (sum its values directly).
   If no row-total column exists, use unit_price × quantity per row, then sum.
   NEVER add both a row-total column AND a unit-price column together — pick ONE.
2. total_orders: sum of the quantity column, or count of rows if no qty column.
3. If a product column exists, group rows BY PRODUCT NAME — compute each product's
   total revenue and total units. List up to 10 products sorted by revenue DESC.
4. If NO product column, list rows individually (up to 10).
5. period_start / period_end: detect from date column; use today if absent.
6. NEVER use phone numbers, customer IDs, invoice IDs, or postal codes as revenue.
7. In 'notes', state exactly which column you used for revenue and whether you multiplied by qty.

Respond ONLY with valid JSON — no markdown, no extra text:
{{
  "total_revenue": <sum using ONLY one revenue column>,
  "total_orders": <sum of quantity or row count>,
  "top_product": "<product name with highest revenue>",
  "period_start": "YYYY-MM-DD",
  "period_end": "YYYY-MM-DD",
  "products": [
    {{"name": "<product name>", "units": <number>, "revenue": <number>}}
  ],
  "notes": "<one sentence: which column used and whether qty was multiplied>"
}}"""

    ai_extract: dict = {}
    try:
        ai_resp = await _groq_client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": extraction_prompt}],
            temperature=0,
        )
        raw_ai = ai_resp.choices[0].message.content or ""
        s = raw_ai.find("{")
        e = raw_ai.rfind("}") + 1
        if s != -1 and e > s:
            ai_extract = json.loads(raw_ai[s:e])
    except Exception as e:
        print(f"Groq extraction failed (likely rate limit): {e}")
        ai_extract = {}

    # ── Fallback: deterministic Python parser (no AI) ─────────────────────────
    # Trigger fallback if Groq produced no products OR all products have 0 revenue
    _ai_products = ai_extract.get("products") or []
    _ai_has_good_data = bool(_ai_products) and any(
        float(p.get("revenue") or 0) > 0 for p in _ai_products
    )
    if not _ai_has_good_data:
        products_data: list[dict] = []
        total_revenue_fb = 0.0
        total_orders_fb  = 0

        # Prefer pre-computed row totals over unit-price columns.
        # If a row-total column exists → use it directly (no qty multiply).
        # If only unit-price column exists → multiply by qty.
        if found_row_total:
            rev_col = found_row_total[0]
            multiply_by_qty = False   # total_amount / total already includes qty
        elif found_unit_price:
            rev_col = found_unit_price[0]
            multiply_by_qty = True    # unit_price × qty = row total
        else:
            rev_col = None
            multiply_by_qty = False

        qty_col = (found_quantity  or [None])[0]
        prd_col = (found_product   or [None])[0]
        dte_col = (found_date      or [None])[0]
        period_dates: list[str] = []

        for i, row in enumerate(all_rows):
            r = {k.lower().strip(): (v or "").strip() for k, v in row.items()}
            name = (r.get(prd_col) if prd_col else None) or "Other Items"
            try:
                qty = int(float(r.get(qty_col) or 1)) if qty_col else 1
            except (ValueError, TypeError):
                qty = 1
            try:
                rev_val = float(r.get(rev_col) or 0) if rev_col else 0.0
            except (ValueError, TypeError):
                rev_val = 0.0

            row_rev = rev_val * qty if multiply_by_qty else rev_val
            total_revenue_fb += row_rev
            total_orders_fb  += qty
            if dte_col and r.get(dte_col):
                period_dates.append(r[dte_col])
            products_data.append({"name": str(name).strip(), "units": qty, "revenue": round(row_rev, 2)})

        # Aggregate by product name
        merged: dict[str, dict] = {}
        for p in products_data:
            k = p["name"] or "Other Items"
            if k not in merged:
                merged[k] = {"name": k, "units": 0, "revenue": 0.0}
            merged[k]["units"]   += p["units"]
            merged[k]["revenue"] += p["revenue"]
        agg_products = sorted(merged.values(), key=lambda x: x["revenue"], reverse=True)[:10]

        # Determine date range from CSV dates (parse common formats)
        def _try_parse_dates(raw: list[str]) -> list[str]:
            out = []
            for v in raw:
                for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%Y/%m/%d"):
                    try:
                        from datetime import datetime as _dtp
                        out.append(_dtp.strptime(v.strip(), fmt).strftime("%Y-%m-%d"))
                        break
                    except Exception:
                        pass
            return out
        parsed_dates = _try_parse_dates(period_dates)
        ps = min(parsed_dates, default=str(date.today()))
        pe = max(parsed_dates, default=str(date.today()))

        ai_extract = {
            "total_revenue": round(total_revenue_fb, 2),
            "total_orders":  total_orders_fb,
            "top_product":   agg_products[0]["name"] if agg_products else "N/A",
            "period_start":  ps,
            "period_end":    pe,
            "products":      agg_products,
            "notes":         (
                f"Used column '{rev_col}' for revenue "
                f"({'row total — not multiplied by qty' if not multiply_by_qty else 'unit price × qty'}); "
                f"product column: '{prd_col or 'none — grouped as Other Items'}'."
            ),
        }

    # ── Parse dates ───────────────────────────────────────────────────────────
    from datetime import datetime as _dt
    def _parse_date(val: str) -> date:
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y"):
            try:
                return _dt.strptime(val, fmt).date()
            except Exception:
                continue
        return date.today()

    period_start_val = _parse_date(str(ai_extract.get("period_start", date.today())))
    period_end_val   = _parse_date(str(ai_extract.get("period_end",   date.today())))

    # Ensure products list is never empty (use CSV row count as fallback)
    products_list = ai_extract.get("products") or [{"name": "Invoice Items", "units": len(csv_lines) - 1, "revenue": float(ai_extract.get("total_revenue", 0))}]

    # ── Resolve UUID product names to actual product names ───────────────────
    # If product names are UUIDs, replace them with actual product names
    resolved_products = []
    for prod in products_list[:10]:
        prod_name = prod.get("name", "")
        try:
            # Check if it's a UUID
            prod_uuid = uuid.UUID(prod_name)
            # Look up product by ID
            prod_result = await db_session.execute(
                select(Product).where(
                    Product.id == prod_uuid,
                    Product.vendor_id == vendor_profile.id
                )
            )
            product_obj = prod_result.scalar_one_or_none()
            if product_obj:
                prod_name = product_obj.name
        except (ValueError, AttributeError):
            # Not a UUID, keep original name
            pass
        
        resolved_products.append({
            "name": prod_name,
            "units": prod.get("units", 0),
            "revenue": prod.get("revenue", 0)
        })
    
    # Update top_product if it's a UUID
    top_product_name = str(ai_extract.get("top_product", ""))
    
    # First try to resolve from ai_extract if it's a UUID
    if top_product_name:
        try:
            top_uuid = uuid.UUID(top_product_name)
            top_result = await db_session.execute(
                select(Product).where(
                    Product.id == top_uuid,
                    Product.vendor_id == vendor_profile.id
                )
            )
            top_product_obj = top_result.scalar_one_or_none()
            if top_product_obj:
                top_product_name = top_product_obj.name
        except (ValueError, AttributeError):
            pass
    
    # If still not resolved or empty, get from resolved_products
    if not top_product_name or top_product_name == "N/A" or len(top_product_name) > 50:
        top_product_name = resolved_products[0]["name"] if resolved_products else "N/A"

    sales_data = {
        "total_revenue": float(ai_extract.get("total_revenue") or 0),
        "total_orders":  int(ai_extract.get("total_orders") or 0),
        "top_product":   top_product_name,
        "products":      resolved_products,
        "notes":         ai_extract.get("notes", ""),
    }

    # ── Step 2: AutoGen ReportAgent generates insights + Plotly chart ─────────
    try:
        report_result = await _report_agent.generate_report(sales_data)
        kpis = report_result["kpis"]
        insights = report_result.get("insights", [])
        chart_json = report_result.get("chart_json", {})
    except Exception as e:
        # If AutoGen fails, use fallback values so the upload doesn't crash
        print(f"AutoGen report generation failed: {e}")
        kpis = {
            "total_revenue": sales_data["total_revenue"],
            "total_orders": sales_data["total_orders"],
            "avg_order_value": sales_data["total_revenue"] / sales_data["total_orders"] if sales_data["total_orders"] else 0,
            "top_product": sales_data["top_product"],
        }
        insights = [
            "⚠️ AI analysis temporarily unavailable. Manual review recommended.",
            f"Total revenue: ₹{sales_data['total_revenue']:,.2f}",
            f"Total orders: {sales_data['total_orders']}",
            f"Top product: {sales_data['top_product']}",
        ]
        chart_json = {}

    # ── Step 3: Save to database ──────────────────────────────────────────────
    new_report = SalesReport(
        id=uuid.uuid4(),
        vendor_id=vendor_profile.id,
        period_start=period_start_val,
        period_end=period_end_val,
        total_revenue=Decimal(str(kpis["total_revenue"])),
        total_orders=kpis["total_orders"],
        top_products={"products": sales_data["products"], "notes": sales_data["notes"]},
        chart_json=chart_json,
        insights=insights,
    )
    db_session.add(new_report)
    
    # ── Step 4: Create order records and update inventory ────────────────────
    try:
        await process_invoice_sales(
            vendor_profile=vendor_profile,
            products_data=sales_data["products"],
            period_end=period_end_val,
            db_session=db_session,
        )
    except Exception as e:
        print(f"Warning: Failed to process invoice sales into orders: {e}")
        # Continue anyway - the report is saved
    
    await db_session.commit()
    await db_session.refresh(new_report)

    return SalesReportOut(
        id=new_report.id,
        period_start=new_report.period_start,
        period_end=new_report.period_end,
        insights=new_report.insights,
        chart_json=new_report.chart_json or {},
        kpis=KpiSummary(**kpis),
        top_products=new_report.top_products,
        created_at=new_report.created_at,
    )
