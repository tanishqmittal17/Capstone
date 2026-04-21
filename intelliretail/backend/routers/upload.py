from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.vision_agent import VisionAgent
from backend.core.auth import require_customer
from backend.core.database import get_db_session
from backend.models.db_models import User
from backend.models.schemas import UploadResponse

router = APIRouter()
_vision = VisionAgent()

_ALLOWED = {"image/jpeg", "image/png", "image/jpg", "image/webp", "application/pdf"}
_MAX = 10 * 1024 * 1024  # 10 MB


@router.post("/", response_model=UploadResponse)
async def upload_file(
    file: UploadFile = File(...),
    upload_type: str = Form(...),
    current_user: User = Depends(require_customer),
    db_session: AsyncSession = Depends(get_db_session),
) -> UploadResponse:
    if upload_type not in ("receipt", "product_photo"):
        raise HTTPException(400, "upload_type must be 'receipt' or 'product_photo'")
    if file.content_type not in _ALLOWED:
        raise HTTPException(400, "Only JPEG, PNG, WebP images and PDF files are allowed")

    data = await file.read()
    if len(data) > _MAX:
        raise HTTPException(400, "File too large. Maximum size is 10 MB")

    result = await (_vision.read_pdf(data) if file.content_type == "application/pdf" else _vision.read_image(data, upload_type))
    return UploadResponse(upload_type=upload_type, s3_url=result["s3_url"], extracted_data=result["extracted_data"])
