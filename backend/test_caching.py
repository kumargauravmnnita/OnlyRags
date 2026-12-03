import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from embedding_cache import CachedEmbeddingFunction, EmbeddingCache
from query_cache import QueryCache
import rag_pipeline
from sql_engine import clear_schema_cache, get_schema
import main


class _DummyEmbeddingFunction:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def name(self) -> str:
        return "dummy"

    def __call__(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        # Deterministic 3D vector based on text content
        vectors = []
        for t in texts:
            s = sum(ord(c) for c in t)
            vectors.append([float((s % 97) + 1), float((len(t) % 31) + 1), 1.0])
        return vectors


class EmbeddingCacheTests(unittest.TestCase):
    def test_l1_lru_eviction_and_l2_persistence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "cache.db"
            cache = EmbeddingCache(max_size=2, db_path=db_path, model_name="test")
            inner = _DummyEmbeddingFunction()
            ef = CachedEmbeddingFunction(inner, cache=cache)

            # Batch with duplicate "alpha"
            res = ef(["alpha", "beta", "alpha"])
            self.assertEqual(len(res), 3)
            self.assertEqual(res[0], res[2])
            self.assertEqual(len(inner.calls), 1)
            self.assertEqual(inner.calls[0], ["alpha", "beta"])

            # Insert "gamma" -> triggers L1 eviction of oldest ("alpha")
            ef(["gamma"])
            stats = cache.stats()
            self.assertEqual(stats["l1_entries"], 2)
            self.assertEqual(stats["l2_entries"], 3)
            self.assertEqual(stats["evictions"], 1)

            # Recreate cache pointing to same SQLite file -> L2 hit without calling inner
            cache2 = EmbeddingCache(max_size=4, db_path=db_path, model_name="test")
            ef2 = CachedEmbeddingFunction(inner, cache=cache2)
            calls_before = len(inner.calls)
            vec = ef2(["alpha"])
            self.assertEqual(vec[0], res[0])
            self.assertEqual(len(inner.calls), calls_before)
            self.assertEqual(cache2.stats()["l2_hits"], 1)

            cache2.clear()
            self.assertEqual(cache2.stats()["l1_entries"], 0)
            self.assertEqual(cache2.stats()["l2_entries"], 0)


class QueryCacheTests(unittest.TestCase):
    def _mock_embed(self, text: str) -> list[float]:
        # Make CR-208 and CR-209 produce identical embeddings to test the entity guard,
        # and make "payout for creator CR-208" vs "creator CR-208 payout details" very similar.
        norm = text.lower()
        if "onboarding" in norm:
            return [0.0, 1.0, 0.0]
        return [1.0, 0.05, 0.0]

    def test_exact_semantic_and_entity_guard(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "qcache.db"
            qc = QueryCache(
                max_size=10,
                ttl_seconds=60,
                semantic_threshold=0.95,
                db_path=db_path,
                embed_fn=self._mock_embed,
            )

            sample_resp = {
                "question": "What was the payout for CR-208?",
                "answer": "Net payout was 45000 INR [SQL: payouts:PAY-8801].",
                "citations": ["[SQL: payouts:PAY-8801]"],
                "sources": [],
                "document_results": 2,
                "sql_results": 1,
                "sql_error": None,
            }
            qc.put("What was the payout for CR-208?", sample_resp)

            # 1. Exact hit (normalized whitespace/case)
            hit, status, _ = qc.get("  what was the payout for cr-208? ")
            self.assertEqual(status, "exact_hit")
            self.assertIsNotNone(hit)

            # 2. Semantic hit (paraphrased, same entity CR-208)
            shit, sstatus, matched = qc.get("Show me creator CR-208 payout details")
            self.assertEqual(sstatus, "semantic_hit")
            self.assertEqual(matched, "What was the payout for CR-208?")
            self.assertIsNotNone(shit)

            # 3. Entity guard blocks false semantic hit for CR-209
            miss, mstatus, _ = qc.get("What was the payout for CR-209?")
            self.assertEqual(mstatus, "miss")
            self.assertIsNone(miss)

            # 4. History isolation
            hmiss, hstatus, _ = qc.get(
                "What was the payout for CR-208?",
                history=[{"role": "user", "content": "Prior question"}],
            )
            self.assertEqual(hstatus, "miss")
            self.assertIsNone(hmiss)

            # 5. Persistence across QueryCache instances
            qc2 = QueryCache(
                max_size=10,
                ttl_seconds=60,
                semantic_threshold=0.95,
                db_path=db_path,
                embed_fn=self._mock_embed,
            )
            phit, pstatus, _ = qc2.get("What was the payout for CR-208?")
            self.assertEqual(pstatus, "exact_hit")
            self.assertIsNotNone(phit)

    def test_ttl_expiration(self):
        qc = QueryCache(max_size=10, ttl_seconds=1, db_path=None, embed_fn=None)
        qc.put("test question", {"answer": "ok"})
        hit, status, _ = qc.get("test question")
        self.assertEqual(status, "exact_hit")
        time.sleep(1.1)
        miss, status2, _ = qc.get("test question")
        self.assertEqual(status2, "miss")
        self.assertIsNone(miss)


class SqlSchemaAndFollowupTests(unittest.TestCase):
    def test_schema_cache_returns_copy(self):
        clear_schema_cache()
        s1 = get_schema()
        s2 = get_schema()
        self.assertEqual(s1, s2)
        s1["fake_table"] = []
        s3 = get_schema()
        self.assertNotIn("fake_table", s3)

    def test_generate_suggested_followups(self):
        followups = rag_pipeline.generate_suggested_followups(
            "What was the payout for CR-208?",
            "CR-208 received payout PAY-8801 approved by EMP-104.",
            [{"source_type": "Database"}],
        )
        self.assertTrue(len(followups) >= 2)
        self.assertTrue(any("CR-208" in f for f in followups))


class ApiCacheEndpointsTests(unittest.TestCase):
    def test_chat_caching_and_admin_endpoints(self):
        main.cache_clear(target="all")

        fake_doc = [{
            "text": "Creator CR-208 onboarding note.",
            "metadata": {
                "citation": "[DOC: test.pdf#p1]",
                "source_type": "document",
                "title": "Test Doc",
                "filename": "test.pdf",
            },
            "distance": 0.1,
            "score": 0.9,
        }]

        with (
            patch("rag_pipeline.retrieve_document_evidence", return_value=fake_doc) as mock_doc,
            patch("rag_pipeline.retrieve_sql_evidence", return_value=([], None)),
            patch("rag_pipeline.generate_text", return_value="CR-208 summary [DOC: test.pdf#p1].") as mock_llm,
        ):
            # 1st call -> cache miss
            d1 = main.chat(main.ChatRequest(question="Summarize CR-208", use_cache=True), raw_request=None)
            self.assertEqual(d1.cache_status, "miss")
            self.assertIsNotNone(d1.latency_ms)
            self.assertEqual(mock_doc.call_count, 1)
            self.assertEqual(mock_llm.call_count, 1)

            # 2nd call -> exact cache hit (no LLM or retrieval call)
            d2 = main.chat(main.ChatRequest(question="summarize cr-208", use_cache=True), raw_request=None)
            self.assertEqual(d2.cache_status, "exact_hit")
            self.assertEqual(mock_doc.call_count, 1)
            self.assertEqual(mock_llm.call_count, 1)

            # 3rd call with use_cache=False -> bypassed
            d3 = main.chat(main.ChatRequest(question="Summarize CR-208", use_cache=False), raw_request=None)
            self.assertEqual(d3.cache_status, "bypassed")
            self.assertEqual(mock_llm.call_count, 2)

        health = main.health_check()
        self.assertEqual(health["status"], "healthy")

        stats = main.cache_stats()
        self.assertGreaterEqual(stats["query_cache"]["exact_hits"], 1)
        self.assertGreaterEqual(stats["telemetry"]["llm_calls_saved"], 1)

        clear_res = main.cache_clear(target="all")
        self.assertEqual(clear_res["cleared"], "all")
        self.assertEqual(clear_res["stats"]["query_cache"]["entries"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
