"""
Quick database setup and seeding script for IntelliRetail.
This script will:
1. Check if PostgreSQL is accessible
2. Create the database if needed
3. Create all tables
4. Run the seed script to populate test data

Usage:
    python setup_and_seed.py
"""

import asyncio
import os
import sys

# Ensure the intelliretail package root is on sys.path
here = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(here)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

import asyncpg
from sqlalchemy.ext.asyncio import create_async_engine


async def check_and_setup_database():
    """Check PostgreSQL connection and create database if needed."""
    
    # Default credentials
    db_user = "postgres"
    db_password = "postgres"
    db_host = "localhost"
    db_port = 5432
    db_name = "intelliretail"
    
    # Check if environment variable is set
    env_url = os.environ.get("DATABASE_URL")
    if env_url:
        print(f"✓ Using DATABASE_URL from environment")
    else:
        print(f"⚠ No DATABASE_URL set, using default: postgres:postgres@localhost:5432")
        print(f"  If this fails, set DATABASE_URL environment variable or ensure PostgreSQL is running.\n")
    
    # Try to connect to the default 'postgres' database first
    try:
        print(f"Connecting to PostgreSQL server at {db_host}:{db_port}...")
        conn = await asyncpg.connect(
            user=db_user,
            password=db_password,
            host=db_host,
            port=db_port,
            database="postgres",  # Connect to default database first
            timeout=5
        )
        print("✓ Connected to PostgreSQL server\n")
        
        # Check if intelliretail database exists
        result = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", db_name
        )
        
        if result:
            print(f"✓ Database '{db_name}' already exists")
        else:
            print(f"Creating database '{db_name}'...")
            await conn.execute(f'CREATE DATABASE {db_name}')
            print(f"✓ Database '{db_name}' created successfully")
        
        await conn.close()
        
        # Now connect to the intelliretail database to set up pgvector
        conn = await asyncpg.connect(
            user=db_user,
            password=db_password,
            host=db_host,
            port=db_port,
            database=db_name
        )
        
        # Try to install pgvector extension (optional, may fail if not installed)
        try:
            await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            print("✓ pgvector extension enabled")
        except Exception as e:
            print(f"⚠ pgvector extension not available (optional): {e}")
        
        await conn.close()
        print("")
        return True
        
    except asyncpg.InvalidPasswordError:
        print("\n❌ ERROR: PostgreSQL password authentication failed!")
        print("\nThe default password 'postgres' didn't work.")
        print("Please set the DATABASE_URL environment variable with your PostgreSQL credentials:")
        print('  $env:DATABASE_URL = "postgresql+asyncpg://postgres:YOUR_PASSWORD@localhost:5432/intelliretail"\n')
        return False
    except Exception as e:
        print(f"\n❌ ERROR: Could not connect to PostgreSQL: {e}")
        print("\nMake sure PostgreSQL is installed and running.")
        print("You can:")
        print("  1. Install PostgreSQL from: https://www.postgresql.org/download/windows/")
        print("  2. Or use Docker: wsl docker-compose up -d db")
        print("  3. Or use WSL to run the full stack with Docker\n")
        return False


async def create_tables():
    """Create all database tables using SQLAlchemy models."""
    
    print("Creating database tables...")
    
    from backend.models.db_models import Base
    from backend.core.config import settings
    
    engine = create_async_engine(settings.database_url, echo=False)
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    await engine.dispose()
    print("✓ All tables created successfully\n")


async def run_seed():
    """Run the seed script to populate test data."""
    
    print("Seeding database with test data...")
    print("-" * 50)
    
    # Import and run the seed function
    from data.seed_database import seed_database
    
    await seed_database()
    
    print("-" * 50)
    print("✓ Database seeding complete!\n")


async def main():
    """Main setup function."""
    
    print("=" * 60)
    print("  IntelliRetail Database Setup & Seeding")
    print("=" * 60)
    print("")
    
    # Step 1: Check and setup database
    if not await check_and_setup_database():
        sys.exit(1)
    
    # Step 2: Create tables
    try:
        await create_tables()
    except Exception as e:
        print(f"❌ ERROR creating tables: {e}\n")
        sys.exit(1)
    
    # Step 3: Run seed
    try:
        await run_seed()
    except Exception as e:
        print(f"❌ ERROR seeding database: {e}\n")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    print("=" * 60)
    print("  ✓ Setup Complete!")
    print("=" * 60)
    print("")
    print("Test accounts created:")
    print("  Email: tanishq1@gmail.com")
    print("  Password: password123")
    print("  Role: vendor")
    print("")
    print("  Email: vendor1@intelliretail.in ... vendor10@intelliretail.in")
    print("  Password: password123")
    print("  Role: vendor")
    print("")
    print("You can now run the server:")
    print("  python run.py")
    print("")


if __name__ == "__main__":
    asyncio.run(main())
