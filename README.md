# IntelliRetail: Retail Management Platform

## Overview
IntelliRetail is a comprehensive retail management platform featuring a Vendor Portal and Customer Portal. It provides:
- Sales analytics and bestsellers
- Invoice upload and processing
- Product and vendor management
- Customer complaint tracking


## Project Structure
```
Retail_Management/
├── intelliretail/
│   ├── main.py                # FastAPI backend entrypoint
│   ├── requirements.txt       # Backend+frontend dependencies (see below)
│   ├── Dockerfile             # Backend Dockerfile
│   ├── backend/
│   │   ├── requirements.txt   # Backend-only dependencies
│   ├── streamlit_app/
│   │   ├── streamlit_app.py   # Streamlit frontend entrypoint
│   │   ├── requirements.txt   # Frontend-only dependencies (if any)
│   │   └── Dockerfile         # Frontend Dockerfile
├── requirements.txt           # Top-level (all-in-one) dependencies
├── docker-compose.yml         # Multi-service orchestration
└── README.md                  # Project documentation
```


## Prerequisites
- Docker & Docker Compose
- Python 3.11+
- (Optional) WSL2 for Windows users


## Quick Start (Docker Compose)
1. Clone the repository and navigate to the project root.
2. Build and start all services:
   ```sh
   docker-compose up --build
   ```
3. Access the services:
   - FastAPI backend: http://localhost:8000
   - Streamlit frontend: http://localhost:8501
   - PostgreSQL: localhost:5432 (user: postgres, password: root, db: intelliretail)
4. (Optional) Seed the database:
   ```sh
   python intelliretail/data/seed_database.py
   ```


## Backend (FastAPI)
- Entrypoint: `intelliretail/main.py`
- API docs: http://localhost:8000/docs
- Environment variable: `DATABASE_URL` (set in docker-compose.yml)
- Major dependencies:
   - fastapi, uvicorn, sqlalchemy, asyncpg, pydantic, python-jose, passlib, redis, boto3, groq, sentence-transformers, torch, transformers, presidio-analyzer, presidio-anonymizer, slowapi, python-multipart, faker, httpx, numpy, pyautogen, langgraph, email-validator, pgvector, chromadb, flaml, thefuzz, plotly, python-dotenv, and more (see requirements.txt)

## Frontend (Streamlit)
- Entrypoint: `intelliretail/streamlit_app/streamlit_app.py`
- Runs on port 8501
- Major dependencies:
   - streamlit, streamlit-chat, plotly, Pillow, pandas, httpx, numpy, and more (see requirements.txt)

## Database (PostgreSQL)
- Default credentials set in `docker-compose.yml`
- Data persisted in Docker volume `pgdata`


## Deployment on Azure
1. Build and push Docker images to Azure Container Registry (ACR) or Docker Hub.
2. Provision Azure Database for PostgreSQL and update `DATABASE_URL`.
3. Deploy backend and frontend containers using Azure Web App for Containers, Azure Container Apps, or AKS.
4. Set environment variables in Azure portal.
5. Ensure all required Python dependencies are installed (see requirements.txt and backend/requirements.txt).


## CSV Invoice Upload
- Use the provided template in the UI.
- ⚠️ Ensure you use `product_name` (not `product_id`) in your CSV uploads.


## License
MIT

---

## Requirements

All dependencies are listed in:
- `requirements.txt` (top-level, all-in-one for Docker Compose)
- `intelliretail/requirements.txt` (backend+frontend)
- `intelliretail/backend/requirements.txt` (backend only, for minimal builds)

If you add new libraries, update the appropriate requirements.txt file.

For more details, see the code and comments in each module.
