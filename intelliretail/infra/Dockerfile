# IntelliRetail API — Dockerfile
# Builds the FastAPI application image.
# The build context should be the intelliretail/ folder.

FROM python:3.11-slim

# Set working directory inside the container.
WORKDIR /app

# Install OS-level dependencies needed by some Python packages.
RUN apt-get update && apt-get install -y \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first (allows Docker layer caching).
COPY backend/requirements.txt ./requirements.txt

# Install all Python dependencies.
RUN pip install --no-cache-dir -r requirements.txt

# Copy the entire intelliretail project into the container.
COPY . .

# Expose the port FastAPI will run on.
EXPOSE 8000

# Start the FastAPI app using uvicorn.
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
