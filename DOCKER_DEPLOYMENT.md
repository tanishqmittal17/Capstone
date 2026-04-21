# Docker Deployment Guide for IntelliRetail

## Prerequisites
- Docker Desktop installed and running
- At least 10GB free disk space
- WSL2 enabled (for Windows)

## Project Structure
```
Retail_Management/
├── docker-compose.yml
└── intelliretail/
    ├── Dockerfile (backend)
    ├── .dockerignore
    ├── backend/
    │   ├── requirements.txt
    │   └── ... (backend code)
    └── streamlit_app/
        ├── Dockerfile (frontend)
        ├── .dockerignore
        ├── requirements.txt
        └── streamlit_app.py
```

## Step-by-Step Deployment

### 1. Clean Up (if redeploying)
```bash
# Stop all running containers
docker-compose down

# Remove old containers, images, and volumes
docker system prune -af --volumes
```

### 2. Build All Services
```bash
# Navigate to project root
cd /mnt/c/Users/tanishqmittal/Downloads/Retail_Management

# Build all services (this will take 10-15 minutes)
docker-compose build --no-cache
```

### 3. Start Services
```bash
# Start all services
docker-compose up

# OR run in detached mode (background)
docker-compose up -d
```

### 4. Verify Services are Running
```bash
# Check container status
docker-compose ps

# View logs
docker-compose logs -f

# View specific service logs
docker-compose logs -f backend
docker-compose logs -f frontend
docker-compose logs -f db
```

### 5. Access the Application
- **Frontend (Streamlit)**: http://localhost:8501
- **Backend API**: http://localhost:8000
- **API Documentation**: http://localhost:8000/docs
- **PostgreSQL Database**: localhost:5432

## Troubleshooting

### Issue: "ModuleNotFoundError: No module named 'psycopg2'"
**Solution**: 
```bash
docker-compose build --no-cache backend
docker-compose up
```

### Issue: "Input/output error" or disk full
**Solution**:
1. Free up disk space on your system
2. Restart Docker Desktop
3. Run: `docker system prune -af --volumes`
4. Retry the build

### Issue: Backend container exits with code 1
**Solution**:
```bash
# Check logs for specific error
docker-compose logs backend

# Rebuild backend
docker-compose build --no-cache backend
docker-compose up
```

### Issue: "Cannot connect to the Docker daemon"
**Solution**:
1. Ensure Docker Desktop is running
2. Check system tray for Docker whale icon
3. Restart Docker Desktop if needed

## Common Commands

### Stop Services
```bash
# Graceful stop
docker-compose down

# Force stop
docker-compose down --remove-orphans
```

### Rebuild Single Service
```bash
# Rebuild backend only
docker-compose build backend

# Rebuild frontend only
docker-compose build frontend
```

### View Database
```bash
# Connect to PostgreSQL
docker exec -it intelliretail-db psql -U postgres -d intelliretail

# Inside PostgreSQL, list tables
\dt

# Exit PostgreSQL
\q
```

### Clean Everything (Nuclear Option)
```bash
# Stop all containers
docker-compose down

# Remove everything
docker system prune -af --volumes

# Rebuild from scratch
docker-compose build --no-cache
docker-compose up
```

## Production Deployment Notes

### Environment Variables
Create a `.env` file in the project root:
```env
DATABASE_URL=postgresql://postgres:root@db:5432/intelliretail
GROQ_API_KEY=your_groq_api_key_here
AWS_ACCESS_KEY_ID=your_aws_key
AWS_SECRET_ACCESS_KEY=your_aws_secret
```

### Health Checks
The services include automatic health checks:
- Backend API health: http://localhost:8000/health
- Database connection verified on startup

### Scaling
To run multiple instances of a service:
```bash
docker-compose up --scale backend=3
```

## Maintenance

### Backup Database
```bash
docker exec intelliretail-db pg_dump -U postgres intelliretail > backup.sql
```

### Restore Database
```bash
docker exec -i intelliretail-db psql -U postgres intelliretail < backup.sql
```

### Update Application
```bash
# Pull latest code
git pull

# Rebuild and restart
docker-compose down
docker-compose build --no-cache
docker-compose up -d
```

## Performance Tips

1. **Increase Docker resources**: 
   - Docker Desktop → Settings → Resources
   - Allocate at least 4GB RAM and 2 CPUs

2. **Use bind mounts for development**:
   - Uncomment volume mounts in docker-compose.yml for hot-reload

3. **Monitor logs**:
   ```bash
   docker-compose logs -f --tail=100
   ```

## Support

If issues persist:
1. Check Docker Desktop is running
2. Ensure you have enough disk space (at least 10GB free)
3. Restart Docker Desktop and your computer
4. Review logs: `docker-compose logs`
