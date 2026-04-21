from pathlib import Path
from typing import List, Dict

import chromadb
from chromadb.config import Settings

from backend.core.config import settings


# Persistent directory inside the intelliretail folder
ROOT = Path(__file__).resolve().parents[2]
PERSIST_DIR = ROOT / ".chroma"
PERSIST_DIR.mkdir(parents=True, exist_ok=True)


def _get_client():
    try:
        # Prefer the newer PersistentClient API which avoids legacy configuration warnings
        return chromadb.PersistentClient(str(PERSIST_DIR))
    except Exception:
        # Fallback to older client construction for compatibility
        return chromadb.Client(Settings(chroma_db_impl="duckdb+parquet", persist_directory=str(PERSIST_DIR)))


def get_or_create_collection(name: str):
    try:
        client = _get_client()
        try:
            return client.get_collection(name)
        except Exception:
            return client.create_collection(name)
    except Exception as e:
        # If Chroma client cannot be constructed (migration/config issues),
        # log and return None so callers can handle missing vectorstore.
        print(f"Chroma client error: {e}")
        return None


def ensure_collections(names: list[str] | None = None):
    """Ensure the named collections exist in Chroma (no-op if Chroma unavailable)."""
    try:
        if names is None:
            names = ["products", "documents"]
        client = _get_client()
        if client is None:
            return
        for n in names:
            try:
                # create_collection will raise if exists, so guard with get_collection
                try:
                    client.get_collection(n)
                except Exception:
                    client.create_collection(n)
            except Exception:
                # ignore issues per-collection
                pass
    except Exception:
        pass


def upsert_documents(docs: List[Dict]):
    """Docs: list of {id, content, embedding, metadata}
    """
    if not docs:
        return
    try:
        col = get_or_create_collection("documents")
        if col is None:
            print("Chroma collection not available; skipping document upsert")
            return
        ids = [str(d["id"]) for d in docs]
        embeddings = [d.get("embedding") for d in docs]
        metadatas = [d.get("metadata", {}) for d in docs]
        documents = [d.get("content") for d in docs]
        col.upsert(ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings)
        # persist
        try:
            _get_client().persist()
        except Exception:
            pass
    except Exception as e:
        print(f"Chroma upsert_documents error: {e}")
        return


def query_documents(embedding: List[float], top_k: int = 5):
    col = get_or_create_collection("documents")
    if col is None:
        # Chroma unavailable — return empty results so callers can fallback to DB
        return []
    resp = col.query(query_embeddings=[embedding], n_results=top_k, include=["documents", "metadatas"]) or {}
    results = []
    for docs, metas, ids in zip(resp.get("documents", []), resp.get("metadatas", []), resp.get("ids", [])):
        # chroma returns lists per query; we asked one query so iterate inner lists
        for d, m, i in zip(docs, metas, ids):
            results.append({"content": d, "metadata": m, "id": i})
    return results


def upsert_products(products: List[Dict]):
    if not products:
        return
    try:
        col = get_or_create_collection("products")
        if col is None:
            print("Chroma collection not available; skipping product upsert")
            return
        ids = [str(p["id"]) for p in products]
        embeddings = [p.get("embedding") for p in products]
        metadatas = [p.get("metadata", {}) for p in products]
        col.upsert(ids=ids, metadatas=metadatas, embeddings=embeddings)
        try:
            _get_client().persist()
        except Exception:
            pass
    except Exception as e:
        print(f"Chroma upsert_products error: {e}")
        return


def query_products(embedding: List[float], top_k: int = 10):
    """Query products collection and return ordered results with distances.

    Returns a list of dicts: [{"id": str, "distance": float|None}, ...]
    If Chroma is unavailable returns an empty list.
    """
    col = get_or_create_collection("products")
    if col is None:
        return []
    # request distances so callers can filter by similarity if desired
    resp = col.query(query_embeddings=[embedding], n_results=top_k, include=["metadatas", "distances"]) or {}
    results = []
    ids_lists = resp.get("ids", [])
    dists_lists = resp.get("distances", [])
    ids_inner = ids_lists[0] if ids_lists else []
    dists_inner = dists_lists[0] if dists_lists else []
    for idx, id_val in enumerate(ids_inner):
        dist = None
        if idx < len(dists_inner):
            try:
                dist = float(dists_inner[idx])
            except Exception:
                dist = None
        results.append({"id": id_val, "distance": dist})
    return results
