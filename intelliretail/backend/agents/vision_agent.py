import asyncio
import base64
import json
import os
import tempfile
import uuid

import boto3
from groq import AsyncGroq
try:
    from unstructured.partition.pdf import partition_pdf
    _unstructured_available = True
except ImportError:
    partition_pdf = None  # type: ignore
    _unstructured_available = False

from backend.core.config import settings
from backend.prompts.prompts import PRODUCT_PHOTO_PROMPT, RECEIPT_EXTRACTION_PROMPT

_client = AsyncGroq(api_key=settings.groq_api_key)


def _to_b64(data: bytes) -> str:
    return base64.b64encode(data).decode("utf-8")


def _parse_json(text: str) -> dict:
    try:
        s, e = text.find("{"), text.rfind("}") + 1
        return json.loads(text[s:e])
    except Exception:
        return {"raw_response": text}


def _extract_pdf(pdf_bytes: bytes) -> str:
    if not _unstructured_available:
        return "[PDF text extraction unavailable: unstructured package not installed]"
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(pdf_bytes)
        path = f.name
    try:
        return "\n".join(str(el) for el in partition_pdf(filename=path))
    finally:
        os.unlink(path)


def _s3_upload(data: bytes, ext: str) -> tuple[str, str]:
    s3 = boto3.client("s3", region_name=settings.aws_region,
                      aws_access_key_id=settings.aws_access_key_id,
                      aws_secret_access_key=settings.aws_secret_access_key)
    key = f"uploads/{uuid.uuid4()}{ext}"
    s3.put_object(Bucket=settings.s3_bucket_name, Key=key, Body=data)
    return f"https://{settings.s3_bucket_name}.s3.{settings.aws_region}.amazonaws.com/{key}", key


class VisionAgent:
    """Reads images and PDFs with Groq vision model and uploads them to S3."""

    async def read_image(self, file_bytes: bytes, upload_type: str) -> dict:
        prompt = RECEIPT_EXTRACTION_PROMPT if upload_type == "receipt" else PRODUCT_PHOTO_PROMPT
        r = await _client.chat.completions.create(
            model=settings.groq_model_vision, temperature=0,
            messages=[{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_to_b64(file_bytes)}"}},
            ]}],
        )
        s3_url, s3_key = await asyncio.to_thread(_s3_upload, file_bytes, ".jpg")
        return {"extracted_data": _parse_json(r.choices[0].message.content), "s3_url": s3_url, "s3_key": s3_key}

    async def read_pdf(self, file_bytes: bytes) -> dict:
        pdf_text = await asyncio.to_thread(_extract_pdf, file_bytes)
        r = await _client.chat.completions.create(
            model=settings.groq_model, temperature=0.2,
            messages=[{"role": "user", "content": f"Summarize this document and extract key information as JSON:\n\n{pdf_text[:4000]}"}],
        )
        s3_url, s3_key = await asyncio.to_thread(_s3_upload, file_bytes, ".pdf")
        return {"extracted_data": _parse_json(r.choices[0].message.content), "s3_url": s3_url, "s3_key": s3_key}
