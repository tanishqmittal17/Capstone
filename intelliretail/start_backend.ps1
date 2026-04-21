# IntelliRetail Backend Starter Script
# Installs dependencies and starts the FastAPI backend server

Write-Host "🚀 Starting IntelliRetail Backend..." -ForegroundColor Cyan

# Install core dependencies
Write-Host "`n📦 Installing dependencies..." -ForegroundColor Yellow
pip install -q fastapi uvicorn[standard] sqlalchemy asyncpg psycopg2-binary aiosqlite `
    python-jose[cryptography] passlib[bcrypt] pydantic pydantic-settings `
    groq chromadb boto3 httpx python-multipart python-dotenv slowapi pgvector `
    thefuzz email-validator aioredis 2>&1 | Out-Null

if ($LASTEXITCODE -eq 0) {
    Write-Host "✅ Dependencies installed" -ForegroundColor Green
} else {
    Write-Host "⚠️  Some packages may have failed, continuing..." -ForegroundColor Yellow
}

# Start the server
Write-Host "`n🌐 Starting backend server on http://localhost:8000..." -ForegroundColor Cyan
python run.py
