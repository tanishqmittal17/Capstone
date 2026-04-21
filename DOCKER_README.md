# IntelliRetail - Docker Deployment Guide

## Quick Start

1. **Clone and setup environment:**
   ```bash
   cd Retail_Management
   cp .env.example .env
   # Edit .env and add your GROQ_API_KEY
   ```

2. **Build and start all services:**
   ```bash
   docker-compose up --build
   ```

3. **Access the application:**
   - Frontend (Streamlit): http://localhost:8501
   - Backend API: http://localhost:8000
   - API Documentation: http://localhost:8000/docs
   - PostgreSQL: localhost:5432

## Services

### Backend (FastAPI)
- Port: 8000
- Tech: Python 3.11, FastAPI, SQLAlchemy, AsyncPG
- Features: AI agents, RAG, authentication, REST API

### Frontend (Streamlit)
- Port: 8501
- Tech: Streamlit, Plotly, HTTPX
- Features: Customer and vendor portals, chat interface

### Database (PostgreSQL)
- Port: 5432
- Version: 15-alpine
- Persistent storage via Docker volume

## Commands

### Start services
```bash
docker-compose up
```

### Start in detached mode
```bash
docker-compose up -d
```

### Rebuild after code changes
```bash
docker-compose up --build
```

### Stop services
```bash
docker-compose down
```

### Stop and remove volumes (⚠️ deletes data)
```bash
docker-compose down -v
```

### View logs
```bash
docker-compose logs -f
docker-compose logs -f backend
docker-compose logs -f frontend
```

### Restart a service
```bash
docker-compose restart backend
```

## Environment Variables

Required:
- `GROQ_API_KEY`: Your Groq API key for AI features

Optional:
- `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`: For S3 storage
- `REDIS_URL`: For session storage (falls back to in-memory)

## Database Initialization

The database schema is created automatically on first startup. To seed demo data:

```bash
docker-compose exec backend python -c "from backend.seed_data import seed_all; import asyncio; asyncio.run(seed_all())"
```

Or manually enter the backend container:
```bash
docker-compose exec backend bash
python -c "from backend.seed_data import seed_all; import asyncio; asyncio.run(seed_all())"
```

## Troubleshooting

### Backend fails to start
1. Check logs: `docker-compose logs backend`
2. Verify DATABASE_URL is correct
3. Ensure PostgreSQL is healthy: `docker-compose ps`

### Database connection errors
```bash
# Reset database
docker-compose down -v
docker-compose up -d db
# Wait 10 seconds for db to initialize
docker-compose up backend frontend
```

### Port already in use
```bash
# Change ports in docker-compose.yml
ports:
  - "8001:8000"  # Backend
  - "8502:8501"  # Frontend
```

### Rebuild without cache
```bash
docker-compose build --no-cache
```

## Production Deployment

1. Set strong passwords in `.env`
2. Use a proper reverse proxy (Nginx/Traefik)
3. Enable HTTPS
4. Set `DEBUG=False`
5. Use managed PostgreSQL (AWS RDS, etc.)
6. Configure backup for `/var/lib/postgresql/data`

## Health Checks

All services include health checks:
- Backend: `/docs` endpoint
- Frontend: Streamlit health endpoint
- Database: `pg_isready` command

Check health status:
```bash
docker-compose ps
```
