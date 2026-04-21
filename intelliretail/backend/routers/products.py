import json
import uuid
from decimal import Decimal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from groq import AsyncGroq
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.rag_agent import embed_query
from backend.core.auth import get_current_user, require_customer, require_vendor
from backend.core.config import settings
from backend.core.database import get_db_session
from backend.models.db_models import CustomerProfile, PriceCheck, Product, VendorProfile
from backend.models.schemas import PriceCheckResponse, ProductOut, ProductSearchResponse

router = APIRouter()
_client = AsyncGroq(api_key=settings.groq_api_key)


async def _vector_search(embedding: list[float], db: AsyncSession, limit: int = 10) -> list[Product]:
    # Fetch products with embeddings and compute cosine similarity in Python (fallback, no pgvector needed)
    result = await db.execute(select(Product).where(Product.embedding.isnot(None)).limit(1000))
    prods = result.scalars().all()
    if not prods:
        return []
    import numpy as np

    def _cosine(a, b):
        a_arr, b_arr = np.array(a), np.array(b)
        return float(np.dot(a_arr, b_arr) / (np.linalg.norm(a_arr) * np.linalg.norm(b_arr) + 1e-9))

    scored = []
    for p in prods:
        if p.embedding:
            scored.append((p, _cosine(embedding, p.embedding)))
    scored.sort(key=lambda x: x[1], reverse=True)
    return [p for p, _ in scored[:limit]]


async def search_by_text(query_text: str, db_session: AsyncSession, category: str | None, min_price: float | None, max_price: float | None) -> list[Product]:
    """Search products by text using ILIKE across name, category, and description."""
    # Split query into words for better matching
    words = [w.strip() for w in query_text.lower().split() if len(w.strip()) > 1]
    
    if words:
        from sqlalchemy import or_
        # Build OR conditions for each word across all searchable fields
        conditions = []
        for word in words:
            conditions.append(Product.name.ilike(f"%{word}%"))
            conditions.append(Product.category.ilike(f"%{word}%"))
            conditions.append(Product.description.ilike(f"%{word}%"))
        
        stmt = select(Product).where(or_(*conditions))
    else:
        # Fallback: original simple search
        stmt = select(Product).where(Product.name.ilike(f"%{query_text}%") | Product.description.ilike(f"%{query_text}%"))
    
    # Apply filters
    if category:
        stmt = stmt.where(Product.category == category)
    if min_price is not None:
        stmt = stmt.where(Product.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    
    return (await db_session.execute(stmt.limit(20))).scalars().all()


def merge_and_deduplicate(vector_results: list, text_results: list) -> list:
    seen, merged = set(), []
    for p in vector_results + text_results:
        if p.id not in seen:
            seen.add(p.id)
            merged.append(p)
    return merged[:10]


@router.get("/search", response_model=ProductSearchResponse)
async def search_products(
    q: str = Query(""),
    category: str | None = Query(None),
    min_price: float | None = Query(None),
    max_price: float | None = Query(None),
    db_session: AsyncSession = Depends(get_db_session),
) -> ProductSearchResponse:
    from typing import List
    from backend.core import vectorstore

    vector_results: list[Product] = []
    products: list[Product] = []

    # If this function is called directly (not via FastAPI), the defaults may be
    # `Query(None)` objects; unwrap them to their underlying values.
    category = getattr(category, "default", category)
    min_price = getattr(min_price, "default", min_price)
    max_price = getattr(max_price, "default", max_price)

    if q:
        from sentence_transformers import SentenceTransformer

        # Compute query embedding and text matches (so exact text matches are preserved)
        model = SentenceTransformer("all-MiniLM-L6-v2")
        q_vec = model.encode(q).tolist()

        # Text matches (exact/substring) for the query
        text_results = await search_by_text(q, db_session, category, min_price, max_price)

        # Vector search via Chroma (returns list of {id, distance})
        hits = vectorstore.query_products(q_vec, top_k=10)
        # If text matches exist, prefer them and return only exact/substring matches.
        if text_results:
            return ProductSearchResponse(products=[ProductOut.model_validate(p) for p in text_results], total=len(text_results))

        if hits:
            # Filter by distance threshold. Smaller distance == more similar.
            # Threshold 0.45 keeps only genuinely relevant results.
            filtered = [h for h in hits if (h.get('distance') is not None and h.get('distance') <= 0.45)]
            if not filtered:
                # No close semantic match — return empty so UI shows "not in stock"
                return ProductSearchResponse(products=[], total=0)
            use_hits = filtered
            ids = [h['id'] for h in use_hits]
            db_products = (await db_session.execute(select(Product).where(Product.id.in_(ids)))).scalars().all()
            # Preserve Chroma ordering while mapping returned string ids to DB models
            id_map = {str(p.id): p for p in db_products}
            ordered = [id_map[i] for i in ids if i in id_map]
            products = ordered
            return ProductSearchResponse(products=[ProductOut.model_validate(p) for p in products], total=len(products))

        # Fallback to Python cosine similarity on DB embeddings
        vector_results = await _vector_search(await embed_query(q), db_session)
        products = merge_and_deduplicate(vector_results, text_results)

    # If no query provided, return empty list
    return ProductSearchResponse(products=[ProductOut.model_validate(p) for p in products], total=len(products))


# GET /products/top-sellers — public leaderboard for the customer home page.
@router.get("/top-sellers", response_model=list[dict])
async def get_top_sellers(
    db_session: AsyncSession = Depends(get_db_session),
) -> list[dict]:
    """Return the top 10 products ranked by (60% units sold + 40% avg rating × 20).
    This endpoint is public — no auth required — so the customer home page loads fast."""
    result = await db_session.execute(text("""
        SELECT p.id, p.name, p.category, p.price, p.stock_qty, p.description,
               COALESCE(SUM(oi.quantity), 0)         AS units_sold,
               COALESCE(AVG(pr.stars), 0)            AS avg_rating,
               (0.6 * COALESCE(SUM(oi.quantity), 0))
                 + (0.4 * COALESCE(AVG(pr.stars), 0) * 20) AS score
        FROM products p
        LEFT JOIN order_items oi ON oi.product_id = p.id
        LEFT JOIN product_ratings pr ON pr.product_id = p.id
        GROUP BY p.id, p.name, p.category, p.price, p.stock_qty, p.description
        ORDER BY score DESC
        LIMIT 10
    """))
    rows = result.fetchall()
    return [
        {
            "id": str(row.id),
            "name": row.name,
            "category": row.category,
            "price": float(row.price),
            "stock_qty": row.stock_qty,
            "description": row.description,
            "units_sold": int(row.units_sold),
            "avg_rating": round(float(row.avg_rating), 1),
            "score": round(float(row.score), 1),
        }
        for row in rows
    ]


async def fetch_market_prices(product_name: str) -> str:
    if not settings.serpapi_key:
        return "No external market data — use your own training knowledge of Indian online retail prices."
    async with httpx.AsyncClient() as hc:
        resp = await hc.get("https://serpapi.com/search",
            params={"q": f"{product_name} price site:amazon.in OR site:flipkart.com", "api_key": settings.serpapi_key, "num": 5}, timeout=10)
    if resp.status_code != 200:
        return "No external market data — use your own training knowledge of Indian online retail prices."
    return " | ".join(r.get("snippet", "") for r in resp.json().get("organic_results", [])[:3])


# GET /products/lookup — resolve product name to UUID for UI dropdowns.
@router.get("/lookup", response_model=list[dict])
async def lookup_products_by_name(
    name: str = Query(""),
    db_session: AsyncSession = Depends(get_db_session),
) -> list[dict]:
    """Return products whose name, category, or description contains the query string (case-insensitive). Public endpoint."""
    if not name or len(name.strip()) < 2:
        return []
    
    from backend.models.db_models import User
    search_term = name.strip()
    
    # Split into words for better matching (e.g., "water bottle" -> ["water", "bottle"])
    words = [w.strip() for w in search_term.split() if len(w.strip()) > 1]
    
    if words:
        # Build OR conditions for each word across name, category, description
        from sqlalchemy import or_
        conditions = []
        for word in words:
            conditions.append(Product.name.ilike(f"%{word}%"))
            conditions.append(Product.category.ilike(f"%{word}%"))
            conditions.append(Product.description.ilike(f"%{word}%"))
        
        stmt = (
            select(Product, VendorProfile, User)
            .join(VendorProfile, VendorProfile.id == Product.vendor_id)
            .join(User, User.id == VendorProfile.user_id)
            .where(or_(*conditions))
            .limit(20)
        )
    else:
        # Fallback: original behavior
        stmt = (
            select(Product, VendorProfile, User)
            .join(VendorProfile, VendorProfile.id == Product.vendor_id)
            .join(User, User.id == VendorProfile.user_id)
            .where(Product.name.ilike(f"%{search_term}%"))
            .limit(8)
        )
    
    results = (await db_session.execute(stmt)).fetchall()
    return [
        {
            "id": str(p.id),
            "name": p.name,
            "category": p.category,
            "price": float(p.price),
            "vendor_email": u.email if u else "N/A",
            "vendor_name": v.store_name if v else "Unknown",
        }
        for p, v, u in results
    ]


class PriceCompareRequest(BaseModel):
    product_name: str


# POST /products/price-compare — name-based price comparison with per-store Groq estimates.
@router.post("/price-compare")
async def price_compare_by_name(
    body: PriceCompareRequest,
    current_user=Depends(require_customer),
    db_session: AsyncSession = Depends(get_db_session),
) -> dict:
    """
    Customer types a product name and gets a price comparison across Amazon, Flipkart, etc.
    Groq AI estimates realistic Indian retail prices even without SerpAPI configured.
    If the product exists in our store, the price record is saved.
    """
    from backend.prompts.prompts import PRICE_COMPARE_PROMPT

    # Try to find the product in our DB using word-based search
    search_words = [w.strip() for w in body.product_name.strip().split() if len(w.strip()) > 1]
    
    if search_words:
        from sqlalchemy import or_
        conditions = []
        for word in search_words:
            conditions.append(Product.name.ilike(f"%{word}%"))
            conditions.append(Product.category.ilike(f"%{word}%"))
        stmt = select(Product).where(or_(*conditions)).limit(1)
    else:
        stmt = select(Product).where(Product.name.ilike(f"%{body.product_name.strip()}%")).limit(1)
    
    product = (await db_session.execute(stmt)).scalar_one_or_none()

    listed_price  = float(product.price)  if product else None
    display_name  = product.name          if product else body.product_name
    category      = product.category      if product else "General"

    market_price_text = await fetch_market_prices(display_name)

    prompt = PRICE_COMPARE_PROMPT.format(
        product_name=display_name,
        category=category,
        listed_price=f"₹{listed_price:.2f}" if listed_price is not None else "Not listed in our store",
        market_prices=market_price_text,
    )
    ai_resp = await _client.chat.completions.create(
        model=settings.groq_model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    try:
        raw = ai_resp.choices[0].message.content or ""
        s, e = raw.find("{"), raw.rfind("}") + 1
        data = json.loads(raw[s:e])
    except Exception:
        fallback = listed_price or 999.0
        data = {
            "our_price": fallback, "amazon_estimate": fallback,
            "flipkart_estimate": fallback, "other_estimate": fallback,
            "market_avg": fallback, "verdict": "fair",
            "price_difference_pct": 0.0,
            "explanation": "Price comparison is temporarily unavailable.",
        }

    # Save price_check record if product is in our store.
    if product:
        cust_result = await db_session.execute(
            select(CustomerProfile).where(CustomerProfile.user_id == current_user.id)
        )
        cust_profile = cust_result.scalar_one_or_none()
        if cust_profile:
            db_session.add(PriceCheck(
                id=uuid.uuid4(),
                product_id=product.id,
                customer_id=cust_profile.id,
                listed_price=product.price,
                market_price=Decimal(str(data.get("market_avg", float(product.price)))),
                verdict=data.get("verdict", "fair"),
                ai_explanation=data.get("explanation", ""),
                flagged_to_vendor=data.get("verdict") == "overpriced",
            ))
            await db_session.commit()

    return {
        "product_name":         display_name,
        "found_in_store":       product is not None,
        "our_price":            listed_price,
        "amazon_estimate":      data.get("amazon_estimate"),
        "flipkart_estimate":    data.get("flipkart_estimate"),
        "other_estimate":       data.get("other_estimate"),
        "market_avg":           data.get("market_avg"),
        "verdict":              data.get("verdict", "fair"),
        "price_difference_pct": data.get("price_difference_pct", 0.0),
        "explanation":          data.get("explanation", ""),
    }


# POST /products/{product_id}/check-price — AI price fairness check.
@router.post("/{product_id}/check-price", response_model=PriceCheckResponse)
async def check_product_price(
    product_id: uuid.UUID,
    current_user=Depends(require_customer),
    db_session: AsyncSession = Depends(get_db_session),
) -> PriceCheckResponse:
    """Compare the product's listed price to market prices and return a fairness verdict."""
    from backend.prompts.prompts import PRICE_CHECK_PROMPT

    product_result = await db_session.execute(select(Product).where(Product.id == product_id))
    product = product_result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # Look up the customer profile for the price_checks record.
    customer_result = await db_session.execute(
        select(CustomerProfile).where(CustomerProfile.user_id == current_user.id)
    )
    customer_profile = customer_result.scalar_one_or_none()

    market_price_text = await fetch_market_prices(product.name)

    filled_prompt = PRICE_CHECK_PROMPT.format(
        product_name=product.name,
        listed_price=float(product.price),
        market_prices=market_price_text,
    )

    gpt_response = await _client.chat.completions.create(
        model=settings.groq_model,
        messages=[{"role": "user", "content": filled_prompt}],
        temperature=0,
    )

    try:
        gpt_text = gpt_response.choices[0].message.content
        start = gpt_text.find("{")
        end = gpt_text.rfind("}") + 1
        result_data = json.loads(gpt_text[start:end])
    except Exception:
        result_data = {"market_price_estimate": float(product.price), "verdict": "fair", "price_difference_pct": 0.0, "explanation": "Could not determine."}

    is_overpriced = result_data.get("verdict") == "overpriced"

    # Save the price check record.
    if customer_profile:
        price_check_record = PriceCheck(
            id=uuid.uuid4(),
            product_id=product_id,
            customer_id=customer_profile.id,
            listed_price=product.price,
            market_price=Decimal(str(result_data.get("market_price_estimate", float(product.price)))),
            verdict=result_data.get("verdict", "fair"),
            ai_explanation=result_data.get("explanation", ""),
            flagged_to_vendor=is_overpriced,
        )
        db_session.add(price_check_record)
        await db_session.commit()

    return PriceCheckResponse(
        product_name=product.name,
        listed_price=product.price,
        market_price_estimate=result_data.get("market_price_estimate", float(product.price)),
        verdict=result_data.get("verdict", "fair"),
        price_difference_pct=result_data.get("price_difference_pct", 0.0),
        explanation=result_data.get("explanation", ""),
    )
