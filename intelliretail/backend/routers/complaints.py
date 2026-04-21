import json
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from groq import AsyncGroq
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.ticket_agent import TicketAgent
from backend.agents.vision_agent import VisionAgent
from backend.core.auth import require_customer
from backend.core.config import settings
from backend.core.database import get_db_session
from backend.models.db_models import (
    CustomerProfile, Order, OrderItem, ProductComplaint, ProductRating
)
from backend.models.schemas import ComplaintOut, RatingCreate, RatingOut
from backend.prompts.prompts import SENTIMENT_ANALYSIS_PROMPT

router = APIRouter()
_groq_client = AsyncGroq(api_key=settings.groq_api_key)
_ticket_agent = TicketAgent()
_vision_agent = VisionAgent()


# Look up the customer profile for the logged-in user.
async def get_customer_profile(user_id: uuid.UUID, db_session: AsyncSession):
    """Return the CustomerProfile for this user, or raise 404."""
    result = await db_session.execute(
        select(CustomerProfile).where(CustomerProfile.user_id == user_id)
    )
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=404, detail="Customer profile not found")
    return profile


# Check that the customer actually purchased this product in the given order.
async def verify_purchase(
    customer_id: uuid.UUID,
    product_id: uuid.UUID,
    order_id: uuid.UUID | None,
    db_session: AsyncSession,
) -> bool:
    """Return True if the customer bought this product in this order, or if order_id is None (skip check)."""
    if order_id is None:
        return True  # Skip verification if no order_id provided
    result = await db_session.execute(
        select(OrderItem).join(Order).where(
            Order.customer_id == customer_id,
            Order.id == order_id,
            OrderItem.product_id == product_id,
        )
    )
    return result.scalar_one_or_none() is not None


# Call GPT to analyze the sentiment of a product review.
async def analyze_review_sentiment(review_text: str) -> float:
    """Return a sentiment score between -1.0 (negative) and 1.0 (positive)."""
    try:
        filled_prompt = SENTIMENT_ANALYSIS_PROMPT.format(review_text=review_text)
        response = await _groq_client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": filled_prompt}],
            temperature=0,
        )
        text = response.choices[0].message.content
        start = text.find("{")
        end = text.rfind("}") + 1
        data = json.loads(text[start:end])
        return float(data.get("sentiment_score", 0.0))
    except Exception:
        # Fallback: simple keyword-based sentiment if AI fails
        text_lower = review_text.lower()
        positive = sum(1 for w in ["good", "great", "excellent", "love", "best", "amazing", "perfect"] if w in text_lower)
        negative = sum(1 for w in ["bad", "terrible", "worst", "hate", "broken", "poor", "awful"] if w in text_lower)
        if positive > negative:
            return 0.6
        elif negative > positive:
            return -0.6
        return 0.0


# POST /products/{product_id}/rate — submit a star rating with a text review.
@router.post("/products/{product_id}/rate", response_model=RatingOut)
async def rate_product(
    product_id: uuid.UUID,
    rating_data: RatingCreate,
    current_user=Depends(require_customer),
    db_session: AsyncSession = Depends(get_db_session),
) -> RatingOut:
    """Save a product rating after verifying the customer purchased the item."""
    if not 1 <= rating_data.stars <= 5:
        raise HTTPException(status_code=400, detail="Stars must be between 1 and 5")

    customer_profile = await get_customer_profile(current_user.id, db_session)

    # Skip purchase verification if order_id is None
    if rating_data.order_id is not None:
        purchased = await verify_purchase(
            customer_profile.id, product_id, rating_data.order_id, db_session
        )
        if not purchased:
            raise HTTPException(status_code=403, detail="You can only rate products you have purchased")

    sentiment_score = await analyze_review_sentiment(rating_data.review_text)

    new_rating = ProductRating(
        id=uuid.uuid4(),
        product_id=product_id,
        customer_id=customer_profile.id,
        order_id=rating_data.order_id,
        stars=rating_data.stars,
        review_text=rating_data.review_text,
        sentiment_score=sentiment_score,
    )
    db_session.add(new_rating)
    await db_session.commit()
    await db_session.refresh(new_rating)
    return RatingOut.model_validate(new_rating)


# POST /complaints — file a complaint with optional photo evidence.
@router.post("/complaints", response_model=ComplaintOut)
async def file_complaint(
    product_id: uuid.UUID = Form(...),
    order_id: str = Form(""),
    complaint_type: str = Form(...),
    description: str = Form(...),
    photo: UploadFile | None = File(None),
    current_user=Depends(require_customer),
    db_session: AsyncSession = Depends(get_db_session),
) -> ComplaintOut:
    """Submit a complaint. If a photo is included, run AI vision analysis on it."""
    customer_profile = await get_customer_profile(current_user.id, db_session)

    # Convert order_id to UUID or None
    order_uuid = None
    if order_id and order_id.strip():
        try:
            order_uuid = uuid.UUID(order_id)
        except ValueError:
            pass  # Invalid UUID, keep as None

    # Analyze photo if one was uploaded.
    photo_analysis = None
    photo_s3_key = None

    if photo:
        photo_bytes = await photo.read()
        vision_result = await _vision_agent.read_image(photo_bytes, "product_photo")
        photo_analysis = vision_result["extracted_data"]
        photo_s3_key = vision_result.get("s3_key")

    # Run AI triage on the complaint text + photo analysis.
    try:
        triage_result = await _ticket_agent.triage(description, photo_analysis)
    except Exception:
        triage_result = {
            "priority": "medium",
            "suggested_action": "Review complaint and respond within 24 hours.",
            "customer_message": "Thank you for your complaint. Our team will review it within 24 hours.",
        }

    new_complaint = ProductComplaint(
        id=uuid.uuid4(),
        product_id=product_id,
        customer_id=customer_profile.id,
        order_id=order_uuid,
        complaint_type=complaint_type,
        description=description,
        photo_s3_key=photo_s3_key,
        ai_priority=triage_result["priority"],
        ai_suggestion=triage_result["suggested_action"],
        status="open",
    )
    db_session.add(new_complaint)
    await db_session.commit()
    await db_session.refresh(new_complaint)

    return ComplaintOut(
        id=new_complaint.id,
        ai_priority=new_complaint.ai_priority,
        customer_message=triage_result["customer_message"],
        status=new_complaint.status,
    )
