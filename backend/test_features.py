import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import HTTPException

import main
from query_cache import SqlPlanCache
import rag_pipeline
from session_store import SessionStore


class SqlPlanCacheAndRateLimiterTests(unittest.TestCase):
    def test_sql_plan_cache(self):
        cache = SqlPlanCache(max_size=4, ttl_seconds=60)
        plan = {"needs_sql": True, "sql": "SELECT 1", "params": []}
        cache.put("What is the payout for CR-208?", plan)
        hit = cache.get("  what is the payout for cr-208? ")
        self.assertEqual(hit, plan)
        self.assertIsNone(cache.get("What is the payout for CR-209?"))
        self.assertEqual(cache.stats()["hits"], 1)

    def test_sliding_window_rate_limiter(self):
        limiter = main.SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        limiter.check("127.0.0.1")
        limiter.check("127.0.0.1")
        with self.assertRaises(HTTPException) as ctx:
            limiter.check("127.0.0.1")
        self.assertEqual(ctx.exception.status_code, 429)


class StreamingAndSourceFilterTests(unittest.TestCase):
    def test_stream_and_source_filter_cache_isolation(self):
        main.cache_clear(target="all")

        fake_doc = [{
            "text": "Email mentioning CR-208.",
            "metadata": {
                "citation": "[EMAIL: EML-0042]",
                "source_type": "email",
                "title": "Payout Exception Email",
                "filename": "emails.json",
            },
            "distance": 0.1,
            "score": 0.9,
        }]

        with (
            patch("rag_pipeline.retrieve_document_evidence", return_value=fake_doc) as mock_doc,
            patch("rag_pipeline.retrieve_sql_evidence", return_value=([], None)),
            patch("rag_pipeline.generate_text_stream", return_value=iter(["CR-208 ", "was approved [EMAIL: EML-0042]."])),
            patch("rag_pipeline.generate_text", return_value="CR-208 unfiltered [EMAIL: EML-0042]."),
        ):
            events = list(
                rag_pipeline.ask_question_stream(
                    "Check CR-208",
                    use_cache=True,
                    source_types=["email"],
                )
            )
            types = [e["type"] for e in events]
            self.assertIn("status", types)
            self.assertIn("token", types)
            self.assertEqual(types[-1], "complete")
            complete_payload = events[-1]["payload"]
            self.assertEqual(complete_payload["cache_status"], "miss")
            self.assertIn("CR-208 was approved", complete_payload["answer"])

            # Same question with different source_types must NOT hit ["email"] cache
            unfiltered = rag_pipeline.ask_question(
                "Check CR-208",
                use_cache=True,
                source_types=None,
            )
            self.assertEqual(unfiltered["cache_status"], "miss")
            self.assertEqual(mock_doc.call_count, 2)


class SessionStoreTests(unittest.TestCase):
    def test_sessions_and_bookmarks_crud(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            store = SessionStore(db_path=Path(tmpdir) / "sessions.db")
            created = store.create_session(
                title="CR-208 Audit",
                messages=[{"role": "user", "content": "Check CR-208"}],
            )
            sid = created["session_id"]
            self.assertEqual(len(store.list_sessions()), 1)

            updated = store.update_session(sid, title="CR-208 Audit Updated")
            self.assertEqual(updated["title"], "CR-208 Audit Updated")
            loaded = store.get_session(sid)
            self.assertEqual(loaded["title"], "CR-208 Audit Updated")

            b1 = store.toggle_bookmark("[EMAIL: EML-0042]", "email", "Payout Email", "Approved by EMP-104")
            self.assertTrue(b1["bookmarked"])
            self.assertEqual(len(store.list_bookmarks()), 1)

            b2 = store.toggle_bookmark("[EMAIL: EML-0042]", "email", "Payout Email", "Approved by EMP-104")
            self.assertFalse(b2["bookmarked"])
            self.assertEqual(len(store.list_bookmarks()), 0)

            self.assertTrue(store.delete_session(sid))
            self.assertIsNone(store.get_session(sid))


if __name__ == "__main__":
    unittest.main(verbosity=2)
