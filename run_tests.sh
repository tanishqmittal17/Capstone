#!/bin/bash

echo "========================================="
echo "IntelliRetail Test Suite Runner"
echo "========================================="
echo ""

# Navigate to project directory
cd "$(dirname "$0")/intelliretail" || exit 1

# Check if virtual environment exists
if [ ! -d "../venv" ]; then
    echo "Virtual environment not found. Creating one..."
    python3 -m venv ../venv
fi

# Activate virtual environment
echo "Activating virtual environment..."
source ../venv/bin/activate || . ../venv/Scripts/activate

# Install test dependencies
echo "Installing test dependencies..."
pip install -q pytest pytest-asyncio pytest-cov httpx aiosqlite

# Run tests with different options
echo ""
echo "Running all tests..."
echo "========================================="
pytest tests/ -v

echo ""
echo "========================================="
echo "Test Summary:"
echo "========================================="
pytest tests/ --tb=no --quiet

echo ""
echo "Running tests with coverage..."
echo "========================================="
pytest tests/ --cov=backend --cov-report=term-missing --cov-report=html

echo ""
echo "========================================="
echo "Test execution complete!"
echo "Coverage report generated in htmlcov/index.html"
echo "========================================="
