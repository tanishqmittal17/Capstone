# IntelliRetail Local Database Setup Script
# This script sets up a local PostgreSQL database for development

Write-Host "IntelliRetail Database Setup" -ForegroundColor Cyan
Write-Host "=============================" -ForegroundColor Cyan
Write-Host ""

# Check if PostgreSQL is installed
$pgPath = Get-Command psql -ErrorAction SilentlyContinue
if (-not $pgPath) {
    Write-Host "ERROR: PostgreSQL is not installed or not in PATH." -ForegroundColor Red
    Write-Host ""
    Write-Host "Please install PostgreSQL 15 from: https://www.postgresql.org/download/windows/" -ForegroundColor Yellow
    Write-Host "Or use Docker to run the database instead." -ForegroundColor Yellow
    Write-Host ""
    exit 1
}

Write-Host "PostgreSQL found: $($pgPath.Source)" -ForegroundColor Green
Write-Host ""

# Prompt for PostgreSQL password
$dbPassword = Read-Host "Enter your PostgreSQL 'postgres' user password" -AsSecureString
$dbPasswordPlain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($dbPassword))

# Set environment variable for the session
$env:PGPASSWORD = $dbPasswordPlain
$env:DATABASE_URL = "postgresql+asyncpg://postgres:$dbPasswordPlain@localhost:5432/intelliretail"

Write-Host "Creating 'intelliretail' database..." -ForegroundColor Cyan

# Try to create the database (ignore if it already exists)
$createDbOutput = psql -U postgres -h localhost -c "CREATE DATABASE intelliretail;" 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host "Database 'intelliretail' created successfully!" -ForegroundColor Green
} else {
    if ($createDbOutput -like "*already exists*") {
        Write-Host "Database 'intelliretail' already exists." -ForegroundColor Yellow
    } else {
        Write-Host "ERROR: Failed to create database." -ForegroundColor Red
        Write-Host $createDbOutput -ForegroundColor Red
        exit 1
    }
}

Write-Host ""
Write-Host "Installing pgvector extension..." -ForegroundColor Cyan
$vectorOutput = psql -U postgres -h localhost -d intelliretail -c "CREATE EXTENSION IF NOT EXISTS vector;" 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host "pgvector extension installed successfully!" -ForegroundColor Green
} else {
    Write-Host "WARNING: Could not install pgvector extension (optional)." -ForegroundColor Yellow
    Write-Host $vectorOutput -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Database setup complete!" -ForegroundColor Green
Write-Host ""
Write-Host "To use this database, set the following environment variable:" -ForegroundColor Cyan
Write-Host "`$env:DATABASE_URL = `"postgresql+asyncpg://postgres:$dbPasswordPlain@localhost:5432/intelliretail`"" -ForegroundColor White
Write-Host ""
Write-Host "Now run:" -ForegroundColor Cyan
Write-Host "  python run.py --seed" -ForegroundColor White
Write-Host ""

# Clean up
$env:PGPASSWORD = $null
