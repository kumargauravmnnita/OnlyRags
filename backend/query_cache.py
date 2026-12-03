from __future__ import annotations

from array import array
from collections import OrderedDict
from contextlib import closing
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
from typing import Any, Callable


DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[1] / ".cache"
DEFAULT_CACHE_DB_PATH = Path(
    os.getenv("CACHE_DB_PATH", str(DEFAULT_CACHE_DIR / "cache.db"))
)
DEFAULT_QUERY_CACHE_MAX_SIZE = int(os.getenv("QUERY_CACHE_MAX_SIZE", "256"))
DEFAULT_QUERY_CACHE_TTL_SECONDS = int(
    os.getenv("QUERY_CACHE_TTL_SECONDS", "3600")
)
DEFAULT_SEMANTIC_THRESHOLD = float(
    os.getenv("QUERY_CACHE_SEMANTIC_THRESHOLD", "0.96")
)

_ENTITY_ID_RE = re.compile(
    r"\b(?:CR|EMP|PAY|TXN|AG|DMCA|INC|PRJ|MSG|EML|SL|EM)-\d+\b",
    re.IGNORECASE,
)
_ARTIFACT_RE = re.compile(
    r"(?:s3://[a-zA-Z0-9._-]+|[a-zA-Z0-9_.-]+\.(?:tar\.gz|csv|pdf|docx|log|json))",
    re.IGNORECASE,
)


def normalize_question(question: str) -> str:
    """Normalize whitespace and casing for exact query cache keys."""
    return re.sub(r"\s+", " ", question.strip().lower())


def extract_query_guards(question: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """
    Extract exact entity IDs and artifact filenames/URIs so semantic query
    caching never matches two different entities (e.g., CR-208 vs CR-209).
    """
    entities = tuple(sorted({m.upper() for m in _ENTITY_ID_RE.findall(question)}))
    artifacts = tuple(sorted({m.lower() for m in _ARTIFACT_RE.findall(question)}))
    return entities, artifacts


def _history_fingerprint(history: list[dict] | None) -> str:
    if not history:
        return "standalone"
    tail = [
        {
            "role": str(m.get("role", "")),
            "content": normalize_question(str(m.get("content", ""))),
        }
        for m in history[-6:]
        if str(m.get("content", "")).strip()
    ]
    if not tail:
        return "standalone"
    raw = json.dumps(tail, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _normalize_source_types(source_types: list[str] | None) -> tuple[str, ...]:
    if not source_types:
        return ()
    return tuple(sorted({str(s).strip().lower() for s in source_types if str(s).strip()}))


def _make_exact_key(
    question: str,
    history: list[dict] | None,
    top_k: int,
    source_types: list[str] | None = None,
) -> str:
    norm_q = normalize_question(question)
    hist_fp = _history_fingerprint(history)
    src_fp = ",".join(_normalize_source_types(source_types)) or "all"
    raw = f"{norm_q}\x00{hist_fp}\x00{top_k}\x00{src_fp}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(a, b):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    return dot / denom if denom > 0.0 else 0.0


def _pack_vector(vector: list[float] | None) -> bytes | None:
    if not vector:
        return None
    return array("f", (float(x) for x in vector)).tobytes()


def _unpack_vector(blob: bytes | None) -> list[float] | None:
    if not blob:
        return None
    arr = array("f")
    arr.frombytes(blob)
    return list(arr)


class QueryCache:
    """
    Thread-safe two-tier RAG query cache with TTL and SQLite persistence:
    - Exact match: normalized question + conversation history + top_k.
    - Semantic match: high-similarity standalone questions guarded by
      identical entity IDs and artifact references.
    """

    def __init__(
        self,
        max_size: int = DEFAULT_QUERY_CACHE_MAX_SIZE,
        ttl_seconds: int = DEFAULT_QUERY_CACHE_TTL_SECONDS,
        semantic_threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
        db_path: Path | str | None = DEFAULT_CACHE_DB_PATH,
        embed_fn: Callable[[str], list[float]] | None = None,
    ) -> None:
        self.max_size = max(1, int(max_size))
        self.ttl_seconds = max(1, int(ttl_seconds))
        self.semantic_threshold = float(semantic_threshold)
        self.db_path = Path(db_path) if db_path is not None else None
        self._embed_fn = embed_fn

        self._lock = threading.RLock()
        self._entries: OrderedDict[str, dict[str, Any]] = OrderedDict()

        self._exact_hits = 0
        self._semantic_hits = 0
        self._misses = 0
        self._evictions = 0
        self._expirations = 0

        if self.db_path is not None:
            self._init_db()
            self._load_from_db()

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
                CREATE TABLE IF NOT EXISTS query_cache (
                    cache_key TEXT PRIMARY KEY,
                    question TEXT NOT NULL,
                    norm_question TEXT NOT NULL,
                    history_fp TEXT NOT NULL,
                    top_k INTEGER NOT NULL,
                    guards_json TEXT NOT NULL,
                    embedding BLOB,
                    response_json TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    last_accessed_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    def _load_from_db(self) -> None:
        if self.db_path is None or not self.db_path.is_file():
            return
        now = time.time()
        with self._connect() as conn:
            conn.execute("DELETE FROM query_cache WHERE expires_at <= ?", (now,))
            conn.commit()
            rows = conn.execute(
                """
                SELECT cache_key, question, norm_question, history_fp, top_k,
                       guards_json, embedding, response_json, created_at, expires_at
                FROM query_cache
                ORDER BY last_accessed_at ASC
                LIMIT ?
                """,
                (self.max_size,),
            ).fetchall()

        for row in rows:
            guards_raw = json.loads(row[5])
            guards = (tuple(guards_raw[0]), tuple(guards_raw[1]))
            self._entries[row[0]] = {
                "cache_key": row[0],
                "question": row[1],
                "norm_question": row[2],
                "history_fp": row[3],
                "top_k": int(row[4]),
                "guards": guards,
                "embedding": _unpack_vector(row[6]),
                "response": json.loads(row[7]),
                "created_at": float(row[8]),
                "expires_at": float(row[9]),
            }

    def _purge_expired_locked(self, now: float) -> None:
        expired_keys = [
            k for k, v in self._entries.items() if v["expires_at"] <= now
        ]
        for k in expired_keys:
            self._entries.pop(k, None)
            self._expirations += 1

        if expired_keys and self.db_path is not None:
            with self._connect() as conn:
                conn.execute("DELETE FROM query_cache WHERE expires_at <= ?", (now,))
                conn.commit()

    def _safe_embed(self, text: str) -> list[float] | None:
        if self._embed_fn is None:
            return None
        try:
            return self._embed_fn(text)
        except Exception:
            return None

    def get(
        self,
        question: str,
        history: list[dict] | None = None,
        top_k: int = 8,
        source_types: list[str] | None = None,
    ) -> tuple[dict[str, Any] | None, str, str | None]:
        """
        Look up a cached RAG response.
        Returns (response_copy | None, cache_status, matched_question | None)
        where cache_status is 'exact_hit', 'semantic_hit', or 'miss'.
        """
        now = time.time()
        exact_key = _make_exact_key(question, history, top_k, source_types=source_types)
        hist_fp = _history_fingerprint(history)
        norm_sources = _normalize_source_types(source_types)

        with self._lock:
            self._purge_expired_locked(now)

            # 1. Exact cache lookup
            entry = self._entries.get(exact_key)
            if entry is not None:
                self._entries.move_to_end(exact_key)
                self._exact_hits += 1
                if self.db_path is not None:
                    with self._connect() as conn:
                        conn.execute(
                            "UPDATE query_cache SET last_accessed_at = ? WHERE cache_key = ?",
                            (now, exact_key),
                        )
                        conn.commit()
                return copy.deepcopy(entry["response"]), "exact_hit", entry["question"]

            # 2. Semantic cache lookup (only for standalone queries or identical history)
            if self._embed_fn is not None and self._entries:
                query_vec = self._safe_embed(normalize_question(question))
                if query_vec is not None:
                    query_guards = extract_query_guards(question)
                    best_entry = None
                    best_score = -1.0

                    for candidate in self._entries.values():
                        if candidate["history_fp"] != hist_fp:
                            continue
                        if candidate["top_k"] != top_k:
                            continue
                        if candidate.get("source_types", ()) != norm_sources:
                            continue
                        if candidate["guards"] != query_guards:
                            continue
                        cand_vec = candidate.get("embedding")
                        if not cand_vec:
                            continue
                        sim = _cosine_similarity(query_vec, cand_vec)
                        if sim >= self.semantic_threshold and sim > best_score:
                            best_score = sim
                            best_entry = candidate

                    if best_entry is not None:
                        self._entries.move_to_end(best_entry["cache_key"])
                        self._semantic_hits += 1
                        return (
                            copy.deepcopy(best_entry["response"]),
                            "semantic_hit",
                            best_entry["question"],
                        )

            self._misses += 1
            return None, "miss", None

    def put(
        self,
        question: str,
        response: dict[str, Any],
        history: list[dict] | None = None,
        top_k: int = 8,
        source_types: list[str] | None = None,
    ) -> None:
        now = time.time()
        expires_at = now + self.ttl_seconds
        exact_key = _make_exact_key(question, history, top_k, source_types=source_types)
        norm_q = normalize_question(question)
        hist_fp = _history_fingerprint(history)
        norm_sources = _normalize_source_types(source_types)
        guards = extract_query_guards(question)
        embedding = self._safe_embed(norm_q)
        stored_response = copy.deepcopy(response)

        with self._lock:
            self._purge_expired_locked(now)

            if exact_key in self._entries:
                self._entries.move_to_end(exact_key)

            self._entries[exact_key] = {
                "cache_key": exact_key,
                "question": question,
                "norm_question": norm_q,
                "history_fp": hist_fp,
                "top_k": top_k,
                "source_types": norm_sources,
                "guards": guards,
                "embedding": embedding,
                "response": stored_response,
                "created_at": now,
                "expires_at": expires_at,
            }

            evicted_keys: list[str] = []
            while len(self._entries) > self.max_size:
                old_key, _ = self._entries.popitem(last=False)
                evicted_keys.append(old_key)
                self._evictions += 1

            if self.db_path is not None:
                with self._connect() as conn:
                    if evicted_keys:
                        placeholders = ",".join("?" for _ in evicted_keys)
                        conn.execute(
                            f"DELETE FROM query_cache WHERE cache_key IN ({placeholders})",
                            evicted_keys,
                        )
                    conn.execute(
                        """
                        INSERT INTO query_cache (
                            cache_key, question, norm_question, history_fp, top_k,
                            guards_json, embedding, response_json, created_at, expires_at, last_accessed_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(cache_key) DO UPDATE SET
                            response_json = excluded.response_json,
                            embedding = excluded.embedding,
                            expires_at = excluded.expires_at,
                            last_accessed_at = excluded.last_accessed_at
                        """,
                        (
                            exact_key,
                            question,
                            norm_q,
                            hist_fp,
                            top_k,
                            json.dumps([list(guards[0]), list(guards[1])]),
                            _pack_vector(embedding),
                            json.dumps(stored_response, ensure_ascii=False),
                            now,
                            expires_at,
                            now,
                        ),
                    )
                    conn.commit()

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._exact_hits = 0
            self._semantic_hits = 0
            self._misses = 0
            self._evictions = 0
            self._expirations = 0
            if self.db_path is not None:
                with self._connect() as conn:
                    conn.execute("DELETE FROM query_cache")
                    conn.commit()

    def stats(self) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            self._purge_expired_locked(now)
            total_hits = self._exact_hits + self._semantic_hits
            total_requests = total_hits + self._misses
            hit_rate = (
                round((total_hits / total_requests) * 100, 1)
                if total_requests > 0
                else 0.0
            )
            return {
                "entries": len(self._entries),
                "max_size": self.max_size,
                "ttl_seconds": self.ttl_seconds,
                "semantic_threshold": self.semantic_threshold,
                "hits": total_hits,
                "exact_hits": self._exact_hits,
                "semantic_hits": self._semantic_hits,
                "misses": self._misses,
                "evictions": self._evictions,
                "expirations": self._expirations,
                "hit_rate_pct": hit_rate,
                "persistence_enabled": self.db_path is not None,
            }


class SqlPlanCache:
    """Thread-safe LRU + TTL cache for generated read-only SQL plans."""

    def __init__(self, max_size: int = 256, ttl_seconds: int = 3600) -> None:
        self.max_size = max(1, int(max_size))
        self.ttl_seconds = max(1, int(ttl_seconds))
        self._lock = threading.RLock()
        self._entries: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self._hits = 0
        self._misses = 0

    def _make_key(self, question: str, history: list[dict] | None) -> str:
        raw = f"{normalize_question(question)}\x00{_history_fingerprint(history)}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, question: str, history: list[dict] | None = None) -> dict[str, Any] | None:
        key = self._make_key(question, history)
        now = time.time()
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                self._misses += 1
                return None
            expires_at, plan = item
            if expires_at <= now:
                self._entries.pop(key, None)
                self._misses += 1
                return None
            self._entries.move_to_end(key)
            self._hits += 1
            return copy.deepcopy(plan)

    def put(self, question: str, plan: dict[str, Any], history: list[dict] | None = None) -> None:
        key = self._make_key(question, history)
        expires_at = time.time() + self.ttl_seconds
        with self._lock:
            self._entries[key] = (expires_at, copy.deepcopy(plan))
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_size:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._hits = 0
            self._misses = 0

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            return {
                "entries": len(self._entries),
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate_pct": round((self._hits / total) * 100, 1) if total else 0.0,
            }
