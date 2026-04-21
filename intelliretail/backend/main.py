from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from backend.core.config import settings
from backend.core.database import create_tables
#from backend.core import vectorstore
from backend.routers import auth, chat, complaints, orders, products, upload, vendor, admin

limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure Chroma collections are present (if Chroma available), then create DB tables.
    try:
        #vectorstore.ensure_collections()
        pass
    except Exception:
        pass
    try:
        await create_tables()
    except Exception as e:
        print(f"⚠️  Database unavailable: {e}. Server will run without persistent DB (use in-memory mode or connect DB later).")
    yield
       # print("App starting...")
       # yield


app = FastAPI(
    title=settings.app_name,
    description="Dual-portal retail AI platform with customer and vendor features",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "*"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

app.include_router(auth.router, prefix="/auth", tags=["Authentication"])
app.include_router(chat.router, prefix="/chat", tags=["AI Chat"])
app.include_router(upload.router, prefix="/upload", tags=["File Upload"])
app.include_router(products.router, prefix="/products", tags=["Products"])
app.include_router(orders.router, prefix="/orders", tags=["Orders"])
app.include_router(complaints.router, prefix="", tags=["Ratings & Complaints"])
app.include_router(vendor.router, prefix="/vendor", tags=["Vendor"])
app.include_router(admin.router, prefix="/admin", tags=["Admin"])


@app.get("/health", tags=["System"])
async def health_check() -> dict:
    return {"status": "ok", "app": settings.app_name}
