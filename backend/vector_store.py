from pathlib import Path
import json
import hashlib
import threading

import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

from embedding_cache import CachedEmbeddingFunction, EmbeddingCache

# Where our vector database will be stored
DB_PATH = Path(__file__).resolve().parents[1] / "chroma_db"

# Name of our collection
COLLECTION_NAME = "mwi_knowledge"

# Cached embedding model (L1 in-memory LRU + L2 SQLite persistence)
_base_embedding_function = DefaultEmbeddingFunction()
embedding_cache = EmbeddingCache(model_name="default")
embedding_function = CachedEmbeddingFunction(
    _base_embedding_function,
    cache=embedding_cache,
)

_client_lock = threading.Lock()
_chroma_client = None


def get_collection():
    """
    Open the persistent ChromaDB database
    and return our knowledge collection.
    """
    global _chroma_client

    with _client_lock:
        if _chroma_client is None:
            _chroma_client = chromadb.PersistentClient(
                path=str(DB_PATH)
            )
        client = _chroma_client

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=embedding_function,
        metadata={"hnsw:space": "cosine"}
    )

    return collection


def embed_text(text: str) -> list[float]:
    """Compute or retrieve a cached embedding vector for a single string."""
    return embedding_function([text])[0]


def get_embedding_cache_stats() -> dict:
    """Return embedding cache hit/miss and size metrics."""
    return embedding_cache.stats()


def clear_embedding_cache() -> None:
    """Clear L1 and L2 embedding caches."""
    embedding_cache.clear()


def clean_metadata(metadata):
    """
    ChromaDB accepts simple metadata values.
    Convert lists and dictionaries into JSON strings.
    Remove None values.
    """

    cleaned = {}

    for key, value in metadata.items():

        if value is None:
            continue

        if isinstance(value, (list, dict)):
            value = json.dumps(value, ensure_ascii=False)

        elif not isinstance(value, (str, int, float, bool)):
            value = str(value)

        cleaned[str(key)] = value

    return cleaned


def generate_id(chunk):
    """
    Generate a stable unique ID for each chunk.
    """

    metadata = chunk.get("metadata", {})

    existing_id = metadata.get("chunk_id")

    if existing_id:
        return str(existing_id)

    unique_text = (
        metadata.get("citation", "")
        + str(metadata.get("chunk_index", 0))
        + chunk["text"]
    )

    return hashlib.sha256(
        unique_text.encode("utf-8")
    ).hexdigest()


def store_chunks(chunks, batch_size=256):
    """
    Store chunks in ChromaDB in small batches.
    """

    collection = get_collection()

    total = len(chunks)

    print("\nSTARTING VECTOR DATABASE INGESTION")
    print("TOTAL CHUNKS:", total)

    for start in range(0, total, batch_size):

        batch = chunks[start:start + batch_size]

        ids = []
        documents = []
        metadatas = []

        for chunk in batch:

            text = chunk["text"].strip()

            if not text:
                continue

            ids.append(generate_id(chunk))
            documents.append(text)

            metadatas.append(
                clean_metadata(
                    chunk.get("metadata", {})
                )
            )

        if ids:
            collection.upsert(
                ids=ids,
                documents=documents,
                metadatas=metadatas
            )

        completed = min(start + batch_size, total)

        print(
            f"Stored {completed:,} / {total:,} chunks"
        )

    print("\nVECTOR DATABASE READY!")
    print("TOTAL STORED:", collection.count())

    return collection


def search_chunks(query, top_k=5):
    """
    Find the most relevant chunks for a question.
    """

    collection = get_collection()

    if collection.count() == 0:
        return []

    results = collection.query(
        query_texts=[query],
        n_results=min(top_k, collection.count())
    )

    matches = []

    for i in range(len(results["ids"][0])):

        matches.append({
            "text": results["documents"][0][i],
            "metadata": results["metadatas"][0][i],
            "distance": results["distances"][0][i]
        })

    return matches