import asyncio
import os
import random
import uuid
import sys

# When this script is executed directly (for example via `python run.py --seed`)
# the working directory or import path may not include the `intelliretail`
# package root. Ensure the package root is on `sys.path` so imports like
# `from backend.models.db_models import User` always resolve correctly.
here = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(here)
if project_root not in sys.path:
    sys.path.insert(0, project_root)
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import asyncpg
from faker import Faker
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Set up DB connection (uses the same URL as the app). Reads from env if available.
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/intelliretail",
)
engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

faker = Faker("en_IN")

# Product categories used across the catalog.
PRODUCT_CATEGORIES = ["Electronics", "Home & Kitchen", "Clothing", "Health & Beauty", "Sports & Fitness"]

# Product data templates for realistic names.
PRODUCT_TEMPLATES = {
    "Electronics": ["Bluetooth Speaker", "Wireless Earbuds", "Smart Watch", "USB-C Hub", "Laptop Stand", "Webcam", "Mechanical Keyboard", "Mouse Pad", "Power Bank", "LED Desk Lamp"],
    "Home & Kitchen": ["Air Fryer", "Electric Kettle", "Rice Cooker", "Non-Stick Pan", "Coffee Maker", "Blender", "Water Purifier", "Microwave", "Mixer Grinder", "Pressure Cooker"],
    "Clothing": ["Cotton T-Shirt", "Denim Jeans", "Formal Shirt", "Kurta Set", "Leggings", "Sports Shorts", "Woolen Sweater", "Saree", "Salwar Suit", "Jacket"],
    "Health & Beauty": ["Face Serum", "Sunscreen SPF 50", "Vitamin C Tablets", "Protein Powder", "Hair Oil", "Shampoo", "Body Lotion", "Lip Balm", "Eye Cream", "Face Wash"],
    "Sports & Fitness": ["Yoga Mat", "Dumbbells Set", "Resistance Bands", "Gym Gloves", "Skipping Rope", "Foam Roller", "Protein Shaker", "Running Shoes", "Cycling Gloves", "Fitness Band"],
}


# Generate a random 384-dimension vector to match the all-MiniLM-L6-v2 sentence-transformer model.
def generate_fake_embedding() -> list[float]:
    """Return a random normalized vector of 384 dimensions."""
    vector = np.random.randn(384).astype(float)
    # Normalize the vector so cosine similarity works correctly.
    vector = vector / np.linalg.norm(vector)
    return vector.tolist()


# Generate a random price for a product based on its category.
def generate_product_price(category: str) -> Decimal:
    """Return a realistic price range based on product category."""
    price_ranges = {
        "Electronics": (299, 9999),
        "Home & Kitchen": (499, 7999),
        "Clothing": (199, 2999),
        "Health & Beauty": (99, 1999),
        "Sports & Fitness": (149, 3999),
    }
    min_price, max_price = price_ranges.get(category, (100, 5000))
    return Decimal(str(round(random.uniform(min_price, max_price), 2)))


# Create 10 vendor users and profiles (2 stores, 5 vendors each).
async def create_vendors(db_session: AsyncSession) -> list[dict]:
    """Insert 10 vendor users and their profiles. Return list of vendor info dicts."""
    from backend.models.db_models import User, VendorProfile
    from backend.core.auth import hash_password

    vendors = []
    store_names = ["TechZone Pvt Ltd", "HomeEssentials Co"]
    store_ids = ["STORE001", "STORE002"]

    # Create the main test account first: tanishq1@gmail.com
    main_vendor_user = User(
        id=uuid.uuid4(),
        email="tanishq1@gmail.com",
        password_hash=hash_password("password123"),
        role="vendor",
    )
    db_session.add(main_vendor_user)
    await db_session.flush()

    main_vendor_profile = VendorProfile(
        id=uuid.uuid4(),
        user_id=main_vendor_user.id,
        store_name="Main Store - Tanishq",
        store_id="STORE001",
    )
    db_session.add(main_vendor_profile)
    await db_session.flush()

    vendors.append({"user_id": main_vendor_user.id, "profile_id": main_vendor_profile.id, "store_id": "STORE001"})

    # Create 10 additional vendor accounts for testing
    for i in range(10):
        store_index = i % 2
        vendor_user = User(
            id=uuid.uuid4(),
            email=f"vendor{i+1}@intelliretail.in",
            password_hash=hash_password("password123"),
            role="vendor",
        )
        db_session.add(vendor_user)
        await db_session.flush()

        vendor_profile = VendorProfile(
            id=uuid.uuid4(),
            user_id=vendor_user.id,
            store_name=f"{store_names[store_index]} - Unit {i+1}",
            store_id=store_ids[store_index],
        )
        db_session.add(vendor_profile)
        await db_session.flush()

        vendors.append({"user_id": vendor_user.id, "profile_id": vendor_profile.id, "store_id": store_ids[store_index]})

    print(f"Created 11 vendor users (including tanishq1@gmail.com)")
    return vendors


# Create 50 customer users and profiles.
async def create_customers(db_session: AsyncSession) -> list[dict]:
    """Insert 50 customer users and their profiles. Return list of customer info dicts."""
    from backend.models.db_models import User, CustomerProfile
    from backend.core.auth import hash_password

    customers = []
    loyalty_tiers = ["bronze", "silver", "gold"]

    for i in range(50):
        customer_user = User(
            id=uuid.uuid4(),
            email=faker.email(),
            password_hash=hash_password("password123"),
            role="customer",
        )
        db_session.add(customer_user)
        await db_session.flush()

        customer_profile = CustomerProfile(
            id=uuid.uuid4(),
            user_id=customer_user.id,
            name=faker.name(),
            phone=faker.phone_number()[:15],
            loyalty_points=random.randint(0, 5000),
            loyalty_tier=random.choice(loyalty_tiers),
        )
        db_session.add(customer_profile)
        await db_session.flush()

        customers.append({"user_id": customer_user.id, "profile_id": customer_profile.id})

    print("Created 50 customer users")
    return customers


# Create 100 products spread across all vendors and categories.
async def create_products(db_session: AsyncSession, vendors: list[dict]) -> list[dict]:
    """Insert 100 products with fake embeddings. Return list of product info dicts."""
    from backend.models.db_models import Product

    products = []
    product_count = 0
    vendor_index = 0  # Round-robin assignment to ensure every vendor gets products

    for category, names in PRODUCT_TEMPLATES.items():
        for name in names:
            # Round-robin: ensures all vendors get equal products
            vendor = vendors[vendor_index % len(vendors)]
            vendor_index += 1
            
            price = generate_product_price(category)
            product = Product(
                id=uuid.uuid4(),
                name=f"{name} - {faker.word().capitalize()}",
                category=category,
                price=price,
                stock_qty=random.randint(10, 200),  # Minimum 10 stock so inventory shows data
                description=faker.paragraph(nb_sentences=3),
                sku=f"SKU-{faker.bothify('??####')}",
                vendor_id=vendor["profile_id"],
                embedding=generate_fake_embedding(),
            )
            db_session.add(product)
            await db_session.flush()
            products.append({"id": product.id, "price": price, "vendor_id": vendor["profile_id"]})
            product_count += 1

    print(f"Created {product_count} products (distributed evenly across {len(vendors)} vendors)")
    return products


# Create 300 orders with 600 order_items (2 items each).
async def create_orders(db_session: AsyncSession, customers: list[dict], products: list[dict]) -> list[dict]:
    """Insert 300 orders and 600 order items. Return list of order info dicts."""
    from backend.models.db_models import Order, OrderItem

    order_statuses = ["placed", "processing", "shipped", "delivered", "cancelled"]
    created_orders = []

    for i in range(300):
        customer = random.choice(customers)
        status = random.choices(order_statuses, weights=[10, 15, 20, 50, 5])[0]
        placed_date = faker.date_time_between(start_date="-90d", end_date="now")

        # Pick 2 random products for this order.
        selected_products = random.sample(products, 2)
        total_price = sum(p["price"] * random.randint(1, 3) for p in selected_products)

        order = Order(
            id=uuid.uuid4(),
            customer_id=customer["profile_id"],
            status=status,
            total_price=Decimal(str(round(total_price, 2))),
            placed_at=placed_date,
        )
        db_session.add(order)
        await db_session.flush()

        for product_info in selected_products:
            quantity = random.randint(1, 3)
            order_item = OrderItem(
                id=uuid.uuid4(),
                order_id=order.id,
                product_id=product_info["id"],
                quantity=quantity,
                unit_price=product_info["price"],
            )
            db_session.add(order_item)

        created_orders.append({
            "id": order.id,
            "customer_id": customer["profile_id"],
            "status": status,
            "products": selected_products,
        })

    await db_session.flush()
    print("Created 300 orders and 600 order items")
    return created_orders


# Create 80 product ratings with fake sentiment scores.
async def create_ratings(db_session: AsyncSession, orders: list[dict]) -> None:
    """Insert 80 product ratings for delivered orders."""
    from backend.models.db_models import ProductRating

    delivered_orders = [o for o in orders if o["status"] == "delivered"]
    sampled_orders = random.sample(delivered_orders, min(80, len(delivered_orders)))

    for order_info in sampled_orders:
        product = random.choice(order_info["products"])
        stars = random.randint(1, 5)
        sentiment = round((stars - 3) / 2 + random.uniform(-0.1, 0.1), 2)

        rating = ProductRating(
            id=uuid.uuid4(),
            product_id=product["id"],
            customer_id=order_info["customer_id"],
            order_id=order_info["id"],
            stars=stars,
            review_text=faker.sentence(nb_words=15),
            sentiment_score=max(-1.0, min(1.0, sentiment)),
        )
        db_session.add(rating)

    await db_session.flush()
    print("Created 80 product ratings")


# Create 30 product complaints with mixed priorities.
async def create_complaints(db_session: AsyncSession, orders: list[dict]) -> None:
    """Insert 30 product complaints with AI priority and suggestion placeholders."""
    from backend.models.db_models import ProductComplaint

    complaint_types = ["defective", "wrong_item", "poor_quality", "missing_parts", "other"]
    priorities = ["low", "medium", "high", "urgent"]
    delivered_orders = [o for o in orders if o["status"] == "delivered"]

    for i in range(30):
        order_info = random.choice(delivered_orders)
        product = random.choice(order_info["products"])

        complaint = ProductComplaint(
            id=uuid.uuid4(),
            product_id=product["id"],
            customer_id=order_info["customer_id"],
            order_id=order_info["id"],
            complaint_type=random.choice(complaint_types),
            description=faker.paragraph(nb_sentences=2),
            ai_priority=random.choice(priorities),
            ai_suggestion="Review the product and contact the customer with a resolution.",
            status=random.choice(["open", "in_review", "resolved"]),
        )
        db_session.add(complaint)

    await db_session.flush()
    print("Created 30 product complaints")


# Create 100 delivery orders for existing orders.
async def create_delivery_orders(db_session: AsyncSession, orders: list[dict]) -> None:
    """Insert 100 delivery records for a random selection of orders."""
    from backend.models.db_models import DeliveryOrder

    delivery_types = ["standard", "express", "scheduled", "pickup"]
    delivery_statuses = ["pending", "in_transit", "delivered"]
    sampled_orders = random.sample(orders, 100)

    for order_info in sampled_orders:
        delivery_type = random.choice(delivery_types)
        delivery = DeliveryOrder(
            id=uuid.uuid4(),
            order_id=order_info["id"],
            delivery_type=delivery_type,
            delivery_address={
                "street": faker.street_address(),
                "city": faker.city(),
                "pincode": faker.postcode(),
                "state": faker.state(),
            },
            estimated_delivery=date.today() + timedelta(days=random.randint(0, 7)),
            delivery_status=random.choice(delivery_statuses),
            delivery_fee=Decimal(str(random.choice([0, 40, 49, 99]))),
            slot_date=date.today() + timedelta(days=2) if delivery_type == "scheduled" else None,
            slot_time="10:00 AM - 12:00 PM" if delivery_type == "scheduled" else None,
        )
        db_session.add(delivery)

    await db_session.flush()
    print("Created 100 delivery orders")


# Create 20 price checks with mixed verdicts.
async def create_price_checks(db_session: AsyncSession, products: list[dict], customers: list[dict]) -> None:
    """Insert 20 price check records with realistic verdicts."""
    from backend.models.db_models import PriceCheck

    verdicts = ["good_deal", "fair", "overpriced"]

    for i in range(20):
        product = random.choice(products)
        customer = random.choice(customers)
        listed_price = product["price"]
        market_price = listed_price * Decimal(str(round(random.uniform(0.7, 1.4), 2)))
        verdict = random.choice(verdicts)

        price_check = PriceCheck(
            id=uuid.uuid4(),
            product_id=product["id"],
            customer_id=customer["profile_id"],
            listed_price=listed_price,
            market_price=market_price.quantize(Decimal("0.01")),
            verdict=verdict,
            ai_explanation=faker.sentence(nb_words=20),
            flagged_to_vendor=(verdict == "overpriced"),
        )
        db_session.add(price_check)

    await db_session.flush()
    print("Created 20 price checks")


# Read a knowledge base file and split it into text chunks.
def split_text_into_chunks(file_text: str, chunk_size: int = 500) -> list[str]:
    """Break the file text into chunks of approximately chunk_size characters."""
    paragraphs = [p.strip() for p in file_text.split("\n\n") if p.strip()]
    chunks = []
    current_chunk = ""

    for paragraph in paragraphs:
        if len(current_chunk) + len(paragraph) < chunk_size:
            current_chunk += paragraph + "\n\n"
        else:
            if current_chunk:
                chunks.append(current_chunk.strip())
            current_chunk = paragraph + "\n\n"

    if current_chunk:
        chunks.append(current_chunk.strip())

    return chunks


# Load knowledge base documents and insert chunks into document_chunks table.
async def load_knowledge_base(db_session: AsyncSession) -> None:
    """Read the 3 knowledge base files and insert chunks with fake embeddings."""
    from backend.models.db_models import DocumentChunk

    knowledge_base_files = [
        "data/knowledge_base/return_policy.txt",
        "data/knowledge_base/shipping_policy.txt",
        "data/knowledge_base/product_catalog.txt",
    ]

    total_chunks = 0
    for file_path in knowledge_base_files:
        try:
            with open(file_path, "r", encoding="utf-8") as knowledge_file:
                file_text = knowledge_file.read()
        except FileNotFoundError:
            print(f"Warning: {file_path} not found, skipping")
            continue

        chunks = split_text_into_chunks(file_text)
        for chunk_text in chunks:
            chunk = DocumentChunk(
                id=uuid.uuid4(),
                content=chunk_text,
                source_file=file_path.split("/")[-1],
                embedding=generate_fake_embedding(),
            )
            db_session.add(chunk)
            total_chunks += 1

        await db_session.flush()

    print(f"Loaded {total_chunks} knowledge base chunks")


# Create inventory alerts for any product with very low stock.
async def create_inventory_alerts(db_session: AsyncSession) -> None:
    """Find products with qty < 20 and insert inventory_alerts rows."""
    from backend.models.db_models import InventoryAlert, Product
    from sqlalchemy import select

    low_stock_result = await db_session.execute(
        select(Product).where(Product.stock_qty < 20)
    )
    low_stock_products = low_stock_result.scalars().all()

    for product in low_stock_products:
        alert_type = "out_of_stock" if product.stock_qty == 0 else "low_stock"
        alert = InventoryAlert(
            id=uuid.uuid4(),
            product_id=product.id,
            alert_type=alert_type,
            threshold=20,
            current_qty=product.stock_qty,
        )
        db_session.add(alert)

    await db_session.flush()
    print(f"Created inventory alerts for {len(low_stock_products)} low-stock products")


# Main function that runs all seed steps in order.
async def seed_database() -> None:
    """Run all seeding steps inside one database session."""
    # Check if we should drop and recreate
    import sys
    drop_and_create = "--drop-and-create" in sys.argv
    
    if drop_and_create:
        print("⚠️  Dropping all tables and recreating database...")
        from backend.models.db_models import Base
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        print("✅ Database recreated successfully!")
    
    try:
        async with AsyncSessionLocal() as db_session:
            # If the DB already contains any users, assume seeding ran before and skip.
            from backend.models.db_models import User
            from sqlalchemy import select
            existing = (await db_session.execute(select(User).limit(1))).scalars().all()
            if existing and not drop_and_create:
                print("Database already appears seeded — skipping seed to avoid duplicates.")
                return

            print("Starting database seeding...")
        vendors = await create_vendors(db_session)
        customers = await create_customers(db_session)
        products = await create_products(db_session, vendors)
        orders = await create_orders(db_session, customers, products)
        await create_ratings(db_session, orders)
        await create_complaints(db_session, orders)
        await create_delivery_orders(db_session, orders)
        await create_price_checks(db_session, products, customers)
        await load_knowledge_base(db_session)
        await create_inventory_alerts(db_session)

        await db_session.commit()
        print("Database seeding complete!")

        # Index document chunks and product embeddings into Chroma for vector search.
        from sqlalchemy import select
        from backend.models.db_models import DocumentChunk, Product
        from backend.core import vectorstore

        chunk_rows = (await db_session.execute(select(DocumentChunk).where(DocumentChunk.embedding.isnot(None)))).scalars().all()
        docs = []
        for c in chunk_rows:
            docs.append({"id": str(c.id), "content": c.content, "embedding": c.embedding, "metadata": {"source_file": c.source_file}})

        prod_rows = (await db_session.execute(select(Product).where(Product.embedding.isnot(None)))).scalars().all()
        prods_to_index = []
        for p in prod_rows:
            prods_to_index.append({"id": str(p.id), "embedding": p.embedding, "metadata": {"name": p.name, "price": float(p.price)}})

        # Run chroma upserts in a thread to avoid blocking the event loop.
        await asyncio.to_thread(vectorstore.upsert_documents, docs)
        await asyncio.to_thread(vectorstore.upsert_products, prods_to_index)
        print("Indexed documents and products into Chroma.")
    except asyncpg.exceptions.InvalidPasswordError:
        print("\nERROR: Database authentication failed for the configured DATABASE_URL.")
        print("Please ensure the DATABASE_URL environment variable matches your Postgres credentials,")
        print("or run the seed script inside the backend container which has the correct DB settings:")
        print("  docker exec -it intelliretail-backend python /app/data/seed_database.py")
        return


if __name__ == "__main__":
    asyncio.run(seed_database())
