from __future__ import annotations

from array import array
from collections import OrderedDict
from contextlib import closing
import hashlib
import os
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any


DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[1] / ".cache"
DEFAULT_CACHE_DB_PATH = Path(
    os.getenv("CACHE_DB_PATH", str(DEFAULT_CACHE_DIR / "cache.db"))
)
DEFAULT_EMBEDDING_CACHE_MAX_SIZE = int(
    os.getenv("EMBEDDING_CACHE_MAX_SIZE", "4096")
)


def _hash_text(model_name: str, text: str) -> str:
    payload = f"{model_name}\x00{text}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _pack_vector(vector: Any) -> bytes:
    arr = array("f", (float(x) for x in vector))
    return arr.tobytes()


def _unpack_vector(blob: bytes) -> list[float]:
    arr = array("f")
    arr.frombytes(blob)
    return list(arr)


class EmbeddingCache:
    """
    Thread-safe two-tier embedding cache:
    - L1: In-memory OrderedDict LRU cache for sub-millisecond lookups.
    - L2: SQLite disk persistence so query embeddings survive restarts.
    """

    def __init__(
        self,
        max_size: int = DEFAULT_EMBEDDING_CACHE_MAX_SIZE,
        db_path: Path | str | None = DEFAULT_CACHE_DB_PATH,
        model_name: str = "default",
    ) -> None:
        self.max_size = max(1, int(max_size))
        self.model_name = model_name
        self.db_path = Path(db_path) if db_path is not None else None

        self._lock = threading.RLock()
        self._l1: OrderedDict[str, list[float]] = OrderedDict()

        self._l1_hits = 0
        self._l2_hits = 0
        self._misses = 0
        self._evictions = 0

        if self.db_path is not None:
            self._init_db()

    def _connect(self) -> closing[sqlite3.Connection]:
        assert self.db_path is not None
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL")
        return closing(conn)

    def _init_db(self) -> None:
        assert self.db_path is not None
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS embedding_cache (
                    cache_key TEXT PRIMARY KEY,
                    model_name TEXT NOT NULL,
                    dim INTEGER NOT NULL,
                    vector BLOB NOT NULL,
                    created_at REAL NOT NULL,
                    last_accessed_at REAL NOT NULL,
                    hit_count INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.commit()

    def _put_l1(self, key: str, vector: list[float]) -> None:
        if key in self._l1:
            self._l1.move_to_end(key)
            self._l1[key] = vector
            return

        self._l1[key] = vector
        while len(self._l1) > self.max_size:
            self._l1.popitem(last=False)
            self._evictions += 1

    def get(self, text: str) -> list[float] | None:
        key = _hash_text(self.model_name, text)
        with self._lock:
            if key in self._l1:
                self._l1.move_to_end(key)
                self._l1_hits += 1
                return list(self._l1[key])

            if self.db_path is not None:
                now = time.time()
                with self._connect() as conn:
                    row = conn.execute(
                        "SELECT vector FROM embedding_cache WHERE cache_key = ?",
                        (key,),
                    ).fetchone()
                    if row is not None:
                        vector = _unpack_vector(row[0])
                        conn.execute(
                            """
                            UPDATE embedding_cache
                            SET last_accessed_at = ?, hit_count = hit_count + 1
                            WHERE cache_key = ?
                            """,
                            (now, key),
                        )
                        conn.commit()
                        self._put_l1(key, vector)
                        self._l2_hits += 1
                        return list(vector)

            self._misses += 1
            return None

    def get_many(self, texts: list[str]) -> tuple[dict[int, list[float]], list[int]]:
        """
        Look up a batch of texts in L1 and L2.
        Returns (hits_by_index, missing_indices).
        """
        hits: dict[int, list[float]] = {}
        missing_indices: list[int] = []
        l2_candidates: list[tuple[int, str]] = []

        with self._lock:
            for idx, text in enumerate(texts):
                key = _hash_text(self.model_name, text)
                if key in self._l1:
                    self._l1.move_to_end(key)
                    self._l1_hits += 1
                    hits[idx] = list(self._l1[key])
                else:
                    l2_candidates.append((idx, key))

            if l2_candidates and self.db_path is not None:
                unique_keys = list({key for _, key in l2_candidates})
                placeholders = ",".join("?" for _ in unique_keys)
                now = time.time()
                with self._connect() as conn:
                    rows = conn.execute(
                        f"SELECT cache_key, vector FROM embedding_cache "
                        f"WHERE cache_key IN ({placeholders})",
                        unique_keys,
                    ).fetchall()
                    l2_map = {row[0]: _unpack_vector(row[1]) for row in rows}
                    if l2_map:
                        found_keys = list(l2_map.keys())
                        upd_placeholders = ",".join("?" for _ in found_keys)
                        conn.execute(
                            f"UPDATE embedding_cache "
                            f"SET last_accessed_at = ?, hit_count = hit_count + 1 "
                            f"WHERE cache_key IN ({upd_placeholders})",
                            [now, *found_keys],
                        )
                        conn.commit()

                for idx, key in l2_candidates:
                    if key in l2_map:
                        vec = l2_map[key]
                        self._put_l1(key, vec)
                        self._l2_hits += 1
                        hits[idx] = list(vec)
                    else:
                        self._misses += 1
                        missing_indices.append(idx)
            else:
                for idx, _ in l2_candidates:
                    self._misses += 1
                    missing_indices.append(idx)

        return hits, missing_indices

    def put_many(self, items: list[tuple[str, Any]]) -> None:
        if not items:
            return

        now = time.time()
        with self._lock:
            db_rows = []
            for text, raw_vec in items:
                vec = [float(x) for x in raw_vec]
                key = _hash_text(self.model_name, text)
                self._put_l1(key, vec)
                if self.db_path is not None:
                    db_rows.append(
                        (key, self.model_name, len(vec), _pack_vector(vec), now, now, 0)
                    )

            if self.db_path is not None and db_rows:
                with self._connect() as conn:
                    conn.executemany(
                        """
                        INSERT INTO embedding_cache
                            (cache_key, model_name, dim, vector, created_at, last_accessed_at, hit_count)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(cache_key) DO UPDATE SET
                            vector = excluded.vector,
                            last_accessed_at = excluded.last_accessed_at
                        """,
                        db_rows,
                    )
                    conn.commit()

    def clear(self) -> None:
        with self._lock:
            self._l1.clear()
            self._l1_hits = 0
            self._l2_hits = 0
            self._misses = 0
            self._evictions = 0
            if self.db_path is not None:
                with self._connect() as conn:
                    conn.execute("DELETE FROM embedding_cache")
                    conn.commit()

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total_hits = self._l1_hits + self._l2_hits
            total_requests = total_hits + self._misses
            hit_rate = (
                round((total_hits / total_requests) * 100, 1)
                if total_requests > 0
                else 0.0
            )

            l2_entries = 0
            if self.db_path is not None and self.db_path.is_file():
                with self._connect() as conn:
                    row = conn.execute(
                        "SELECT COUNT(*) FROM embedding_cache"
                    ).fetchone()
                    l2_entries = int(row[0]) if row else 0

            return {
                "l1_entries": len(self._l1),
                "l2_entries": l2_entries,
                "max_size": self.max_size,
                "hits": total_hits,
                "l1_hits": self._l1_hits,
                "l2_hits": self._l2_hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "hit_rate_pct": hit_rate,
                "persistence_enabled": self.db_path is not None,
            }


class CachedEmbeddingFunction:
    """
    ChromaDB-compatible EmbeddingFunction wrapper that caches embeddings
    in memory (L1 LRU) and on disk (L2 SQLite), deduplicating repeated texts
    within and across requests.
    """

    def __init__(
        self,
        inner_ef: Any,
        cache: EmbeddingCache | None = None,
    ) -> None:
        self._inner = inner_ef
        model_name = inner_ef.name() if hasattr(inner_ef, "name") else "default"
        self.cache = cache or EmbeddingCache(model_name=model_name)

    def __call__(self, input: list[str]) -> list[list[float]]:
        texts = list(input)
        if not texts:
            return []

        hits, missing_indices = self.cache.get_many(texts)

        if missing_indices:
            # Deduplicate missing texts so identical strings in the same batch
            # are only embedded once.
            unique_missing_texts: list[str] = []
            text_to_indices: dict[str, list[int]] = {}
            for idx in missing_indices:
                text = texts[idx]
                if text not in text_to_indices:
                    text_to_indices[text] = []
                    unique_missing_texts.append(text)
                text_to_indices[text].append(idx)

            computed = self._inner(unique_missing_texts)
            to_store: list[tuple[str, Any]] = []
            for text, vec in zip(unique_missing_texts, computed):
                vec_list = [float(x) for x in vec]
                to_store.append((text, vec_list))
                for idx in text_to_indices[text]:
                    hits[idx] = vec_list

            self.cache.put_many(to_store)

        return [hits[i] for i in range(len(texts))]

    def embed_query(self, input: list[str] | str) -> list[list[float]]:
        if isinstance(input, str):
            return self([input])
        return self(list(input))

    @staticmethod
    def name() -> str:
        return "default"

    def get_config(self) -> dict[str, Any]:
        if hasattr(self._inner, "get_config"):
            return self._inner.get_config()
        return {}

    def default_space(self) -> str:
        if hasattr(self._inner, "default_space"):
            return self._inner.default_space()
        return "cosine"

    def supported_spaces(self) -> list[str]:
        if hasattr(self._inner, "supported_spaces"):
            return self._inner.supported_spaces()
        return ["cosine", "l2", "ip"]

    def is_legacy(self) -> bool:
        if hasattr(self._inner, "is_legacy"):
            return self._inner.is_legacy()
        return False
