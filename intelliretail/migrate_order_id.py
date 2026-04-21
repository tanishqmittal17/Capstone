"""
Database migration script to make order_id columns nullable.
Run this script if you encounter errors when submitting ratings/complaints without order_id.

Usage: python migrate_order_id.py
"""
import os
import psycopg2


def migrate():
    """Make order_id nullable in product_ratings and product_complaints tables."""
    # Get database URL from environment
    db_url = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/intelliretail")
    
    # Parse URL to connection parameters
    # Format: postgresql://user:pass@host:port/dbname
    try:
        from urllib.parse import urlparse
        result = urlparse(db_url)
        
        conn = psycopg2.connect(
            host=result.hostname,
            port=result.port or 5432,
            user=result.username,
            password=result.password,
            database=result.path[1:]  # Remove leading /
        )
        cursor = conn.cursor()
        
        print("Making order_id nullable in product_ratings...")
        cursor.execute("""
            ALTER TABLE product_ratings 
            ALTER COLUMN order_id DROP NOT NULL;
        """)
        
        print("Making order_id nullable in product_complaints...")
        cursor.execute("""
            ALTER TABLE product_complaints 
            ALTER COLUMN order_id DROP NOT NULL;
        """)
        
        conn.commit()
        cursor.close()
        conn.close()
        
        print("✅ Migration complete! order_id is now optional in both tables.")
    except Exception as e:
        print(f"❌ Migration failed: {e}")
        print("\nAlternative: Drop and recreate the database:")
        print("  python data/seed_database.py --drop-and-create")


if __name__ == "__main__":
    migrate()
