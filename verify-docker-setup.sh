#!/bin/bash

echo "========================================="
echo "Docker Setup Verification Script"
echo "========================================="
echo ""

# Check if Docker is running
echo "1. Checking Docker..."
if docker info > /dev/null 2>&1; then
    echo "✓ Docker is running"
else
    echo "✗ Docker is NOT running. Please start Docker Desktop."
    exit 1
fi

# Check disk space
echo ""
echo "2. Checking disk space..."
df -h | grep -E "Filesystem|/$|/mnt/c"

# Check if required files exist
echo ""
echo "3. Checking required files..."

files=(
    "docker-compose.yml"
    "intelliretail/Dockerfile"
    "intelliretail/backend/requirements.txt"
    "intelliretail/streamlit_app/Dockerfile"
    "intelliretail/streamlit_app/requirements.txt"
)

for file in "${files[@]}"; do
    if [ -f "$file" ]; then
        echo "✓ $file exists"
    else
        echo "✗ $file NOT FOUND"
    fi
done

# Check Docker Compose version
echo ""
echo "4. Docker Compose version:"
docker-compose --version

# Summary
echo ""
echo "========================================="
echo "Verification complete!"
echo "========================================="
echo ""
echo "Next steps:"
echo "1. Run: docker-compose build --no-cache"
echo "2. Run: docker-compose up"
echo "3. Access frontend at: http://localhost:8501"
echo "4. Access backend at: http://localhost:8000"
