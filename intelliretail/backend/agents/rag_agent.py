import asyncio

from groq import AsyncGroq
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import settings
from backend.core import vectorstore
from backend.prompts.prompts import CUSTOMER_RAG_PROMPT, VENDOR_RAG_PROMPT

_client = AsyncGroq(api_key=settings.groq_api_key)
_embed_model = None  # Lazy-loaded on first use to avoid Docker image bloat
TOP_K = 5


async def embed_query(query: str) -> list[float]:
    """Return a 384-dim embedding vector using a local sentence-transformers model.
    Model is lazy-loaded on first call so it doesn't block container startup.
    """
    global _embed_model
    if _embed_model is None:
        from sentence_transformers import SentenceTransformer  # noqa: PLC0415
        _embed_model = SentenceTransformer("all-MiniLM-L6-v2")
    arr = await asyncio.to_thread(_embed_model.encode, query)
    return arr.tolist()


async def _search_chunks(embedding: list[float], db: AsyncSession) -> list[dict]:
    # Prefer querying Chroma vectorstore; fall back to DB if Chroma empty.
    hits = vectorstore.query_documents(embedding, top_k=TOP_K)
    if hits:
        return [{"content": h["content"], "source_file": h.get("metadata", {}).get("source_file", "")} for h in hits]

    # Fallback: read chunks from DB and compute locally (rare path)
    from sqlalchemy import select
    from backend.models.db_models import DocumentChunk

    rows = (await db.execute(select(DocumentChunk).where(DocumentChunk.embedding.isnot(None)))).scalars().all()
    if not rows:
        return []
    # compute similarities locally
    import numpy as np

    def _cosine(a, b):
        a_arr, b_arr = np.array(a), np.array(b)
        return float(np.dot(a_arr, b_arr) / (np.linalg.norm(a_arr) * np.linalg.norm(b_arr) + 1e-9))

    scored = [(row, _cosine(embedding, row.embedding)) for row in rows if row.embedding]
    scored.sort(key=lambda x: x[1], reverse=True)
    return [{"content": r.content, "source_file": r.source_file} for r, _ in scored[:TOP_K]]


async def _search_products(embedding: list[float], db: AsyncSession, query: str = "") -> list[dict]:
    """Search for products using multiple strategies: vector, text, and full scan."""
    from sqlalchemy import select, or_, func
    from backend.models.db_models import Product, OrderItem
    from uuid import UUID
    
    results = []
    
    # Strategy 1: Try Chroma vector search first
    try:
        hits = vectorstore.query_products(embedding, top_k=10)
        if hits:
            product_ids = [UUID(h["id"]) for h in hits[:10]]
            rows = (await db.execute(select(Product).where(Product.id.in_(product_ids)))).scalars().all()
            if rows:
                results = [{"name": p.name, "category": p.category, "price": float(p.price), "description": p.description or ""} for p in rows[:5]]
                if results:
                    return results
    except Exception as e:
        print(f"Vector search failed: {e}")
    
    # Strategy 2: Text-based search using ILIKE for case-insensitive matching
    if query:
        # Extract ALL words from query (no length restriction)
        words = [w.strip() for w in query.lower().split() if w.strip()]
        
        if words:
            # Build search conditions for each word
            conditions = []
            for word in words:
                # Search in name, category, and description using ILIKE
                conditions.append(Product.name.ilike(f"%{word}%"))
                conditions.append(Product.category.ilike(f"%{word}%"))
                if word not in ["a", "an", "the", "is", "are", "for", "to", "in"]:  # Skip common words
                    conditions.append(Product.description.ilike(f"%{word}%"))
            
            if conditions:
                stmt = select(Product).where(or_(*conditions)).limit(20)
                rows = (await db.execute(stmt)).scalars().all()
                if rows:
                    results = [{"name": p.name, "category": p.category, "price": float(p.price), "description": p.description or ""} for p in rows[:5]]
                    if results:
                        return results
    
    # Strategy 3: Get popular/recent products as fallback
    stmt = (
        select(Product)
        .outerjoin(OrderItem, OrderItem.product_id == Product.id)
        .group_by(Product.id)
        .order_by(func.count(OrderItem.id).desc())
        .limit(10)
    )
    rows = (await db.execute(stmt)).scalars().all()
    
    # Strategy 4: If still no results, get ANY products from database
    if not rows:
        stmt = select(Product).limit(10)
        rows = (await db.execute(stmt)).scalars().all()
    
    return [{"name": p.name, "category": p.category, "price": float(p.price), "description": p.description or ""} for p in rows[:5]]


class RagAgent:
    """Answers questions using knowledge-base chunks + product data + Groq LLM."""

    async def answer(self, question: str, user_role: str, db: AsyncSession) -> dict:
        embedding = await embed_query(question)
        
        # Search both documents and products
        chunks = await _search_chunks(embedding, db)
        products = await _search_products(embedding, db, question)  # Pass query for text search
        
        # Detect if this is a product query
        question_lower = question.lower()
        product_keywords = [
            "product", "buy", "purchase", "best", "recommend", "price", "cheap", "expensive", "which",
            "want", "need", "looking for", "suggest", "good", "great", "top", "show", "find",
            "speaker", "headphone", "laptop", "phone", "shirt", "watch", "keyboard", "shoes", "jacket",
            "cloth", "electronic", "item", "thing"
        ]
        is_product_query = any(word in question_lower for word in product_keywords)
        
        # Strategy 1: Answer product queries with product data
        if is_product_query and products:
            # Build product context
            product_context = "Available products:\n" + "\n".join([
                f"- {p['name']} ({p['category']}) - ₹{p['price']:.0f}" + (f": {p['description']}" if p['description'] else "")
                for p in products
            ])
            
            try:
                prompt = f"""You are IntelliRetail, a friendly shopping assistant helping customers find the perfect products.

Available products in our catalog:
{product_context}

Customer question: {question}

Provide a helpful, conversational recommendation:
1. Acknowledge their request
2. Recommend 1-2 best matching products with names and prices
3. Briefly explain why they're good choices
4. Keep it friendly and concise (2-3 sentences max)

Do NOT mention source files or policies. Focus on the products."""
                
                r = await _client.chat.completions.create(
                    model=settings.groq_model, messages=[{"role": "user", "content": prompt}], temperature=0.3,
                )
                return {"answer": r.choices[0].message.content, "source": "product_catalog", "chunks": []}
            except Exception as e:
                print(f"Product recommendation failed: {e}")
                # Fallback to simple list
                return {"answer": f"Here are some products we have: {', '.join([p['name'] for p in products[:3]])}. Would you like to know more about any of these?", "source": "product_catalog", "chunks": []}
        
        # Strategy 2: Use document chunks for policy questions
        if chunks:
            context = "\n\n".join(c["content"] for c in chunks)
            source = chunks[0]["source_file"]
            try:
                prompt = (VENDOR_RAG_PROMPT if user_role == "vendor" else CUSTOMER_RAG_PROMPT).format(
                    context=context, question=question, source_name=source,
                )
                r = await _client.chat.completions.create(
                    model=settings.groq_model, messages=[{"role": "user", "content": prompt}], temperature=0.2,
                )
                return {"answer": r.choices[0].message.content, "source": source, "chunks": [c["content"] for c in chunks]}
            except Exception as e:
                print(f"Policy answer failed: {e}")
        
        # Strategy 3: General conversation fallback
        try:
            r = await _client.chat.completions.create(
                model=settings.groq_model, temperature=0.5,
                messages=[
                    {"role": "system", "content": "You are IntelliRetail assistant. Be helpful and friendly. If you don't know something specific about products or policies, be honest and offer to connect them to support."},
                    {"role": "user", "content": question},
                ],
            )
            return {"answer": r.choices[0].message.content, "source": "general", "chunks": []}
        except Exception:
            return {"answer": "I'm here to help! Could you please rephrase your question or let me know if you'd like to speak with our support team?", "source": "none", "chunks": []}
