"""
Comprehensive evaluation and end-to-end test suite for OnlyRags.
Tests:
1. Ingestion & Citation integrity (DOCX + PDF)
2. SQL read-only & security guards
3. Vector search across all 6 source types
4. Multi-category RAG Q&A evaluation + follow-up memory + unknown question handling
"""

import json
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from docx_loader import load_docx
from document_loader import load_pdf
from sql_engine import execute_readonly_query, get_schema
from vector_store import get_collection, search_chunks
from rag_pipeline import (
    ask_question,
    extract_citations_from_answer,
    build_search_query,
)


def run_unit_and_security_checks() -> list[dict]:
    results = []

    # 1. DOCX loader check
    docs_dir = Path(__file__).resolve().parents[2] / "mwi_dataset" / "documents"
    docx_files = sorted(docs_dir.glob("*.docx"))
    docx_total = sum(len(load_docx(f)) for f in docx_files)
    results.append({
        "check": "DOCX pure-Python loader (5 files)",
        "passed": len(docx_files) == 5 and docx_total > 100,
        "detail": f"{len(docx_files)} files, {docx_total} records",
    })

    # 2. PDF loader check
    pdf_files = sorted(docs_dir.glob("*.pdf"))
    pdf_total = sum(len(load_pdf(f)) for f in pdf_files)
    results.append({
        "check": "PDF pypdf loader (20 files)",
        "passed": len(pdf_files) == 20 and pdf_total == 63,
        "detail": f"{len(pdf_files)} files, {pdf_total} pages",
    })

    # 3. SQL read-only & injection protection
    unsafe_queries = [
        "DELETE FROM payouts",
        "DROP TABLE creators",
        "PRAGMA table_info(creators)",
        "SELECT * FROM creators; DROP TABLE payouts",
        "SELECT * FROM (ATTACH DATABASE 'x.db' AS x)",
    ]
    blocked_all = True
    for q in unsafe_queries:
        try:
            execute_readonly_query(q)
            blocked_all = False
        except ValueError:
            pass

    results.append({
        "check": "SQLite read-only & unsafe query rejection",
        "passed": blocked_all and len(get_schema()) >= 10,
        "detail": f"Blocked {len(unsafe_queries)} unsafe queries; {len(get_schema())} tables in schema",
    })

    # 4. Citation extraction
    sample = "Payout was 50000 [SQL: payouts:PAY-8801] per policy [DOC: Cloud_Configuration_Standard.pdf#p1, DOC: Cloud_Configuration_Standard.pdf#p2]."
    cites = extract_citations_from_answer(sample)
    results.append({
        "check": "Citation parser (single & multi)",
        "passed": cites == [
            "[SQL: payouts:PAY-8801]",
            "[DOC: Cloud_Configuration_Standard.pdf#p1]",
            "[DOC: Cloud_Configuration_Standard.pdf#p2]",
        ],
        "detail": f"Extracted {len(cites)} citations",
    })

    # 5. Follow-up query enrichment
    enriched = build_search_query(
        "Who approved it?",
        [{"role": "user", "content": "What was the payout for CR-208?"}],
    )
    results.append({
        "check": "Conversation memory query enrichment",
        "passed": "CR-208" in enriched,
        "detail": enriched,
    })

    return results


def run_vector_search_checks() -> list[dict]:
    collection = get_collection()
    count = collection.count()
    checks = [
        ("PDF security policies", "cloud configuration standard security policy", "pdf"),
        ("DOCX onboarding procedures", "creator onboarding checklist stages", "docx"),
        ("Email discussions", "email discussion creator payout DMCA", "json"),
        ("Slack conversations", "Slack investigation message channel", "json"),
        ("Cloud audit logs", "cloud_acl_audit unauthorized access", "jsonl"),
        ("Payment transactions", "payment_gateway failed transaction", "csv"),
    ]

    results = [{
        "check": "ChromaDB total vector count",
        "passed": count >= 49100,
        "detail": f"{count:,} vectors indexed",
    }]

    for label, query, expected_fmt in checks:
        hits = search_chunks(query, top_k=5)
        formats = [h["metadata"].get("format") for h in hits]
        citations = [h["metadata"].get("citation") for h in hits]
        results.append({
            "check": f"Vector search: {label}",
            "passed": len(hits) > 0 and all(citations),
            "detail": f"top formats={formats[:3]}, top citation={citations[0] if citations else None}",
        })

    return results


EVAL_QUESTIONS = [
    {
        "category": "Creator payouts",
        "question": "What was the gross and net payout for creator CR-208?",
        "expect_sql": True,
        "expect_citations": True,
    },
    {
        "category": "Payment investigation",
        "question": "Which employee approved the payout for creator CR-208?",
        "expect_sql": True,
        "expect_citations": True,
    },
    {
        "category": "Creator onboarding (DOCX)",
        "question": "Explain all six gates in the Creator Onboarding Checklist.",
        "expect_sql": False,
        "expect_citations": True,
    },
    {
        "category": "KYC",
        "question": "What happens when a creator's KYC is pending?",
        "expect_sql": False,
        "expect_citations": True,
    },
    {
        "category": "DMCA",
        "question": "Find creators with unresolved DMCA strikes.",
        "expect_sql": True,
        "expect_citations": True,
    },
    {
        "category": "Employees & Incidents",
        "question": "Identify employees involved in recent security or fraud incidents.",
        "expect_sql": True,
        "expect_citations": True,
    },
    {
        "category": "Emails",
        "question": "Summarise email discussions about creator CR-208 or HDFC fraud alerts.",
        "expect_sql": False,
        "expect_citations": True,
    },
    {
        "category": "Slack",
        "question": "What did employees discuss in Slack about suspicious payouts or creator investigations?",
        "expect_sql": False,
        "expect_citations": True,
    },
    {
        "category": "Cloud logs",
        "question": "Find suspicious access events in cloud ACL or auth logs.",
        "expect_sql": False,
        "expect_citations": True,
    },
    {
        "category": "Payment logs",
        "question": "Investigate failed payment transactions in the payment gateway logs.",
        "expect_sql": False,
        "expect_citations": True,
    },
    {
        "category": "Cross-source",
        "question": "Investigate the suspicious activity involving creator CR-208 and identify any related financial or employee activity.",
        "expect_sql": True,
        "expect_citations": True,
    },
    {
        "category": "PDF Security Policy",
        "question": "What are the key requirements in the Cloud Configuration Standard PDF?",
        "expect_sql": False,
        "expect_citations": True,
    },
    {
        "category": "Unknown / Out-of-scope",
        "question": "What was OnlyRags' Q4 2029 Mars office electricity bill?",
        "expect_sql": False,
        "expect_citations": False,
        "expect_insufficient": True,
    },
]


def run_rag_evaluation() -> list[dict]:
    eval_results = []
    for idx, item in enumerate(EVAL_QUESTIONS):
        if idx > 0:
            time.sleep(6)
        start = time.time()
        try:
            res = ask_question(item["question"])
            elapsed = round(time.time() - start, 2)
            ans_lower = res["answer"].lower()

            insufficient_phrases = (
                "insufficient",
                "do not have",
                "no evidence",
                "not find",
                "no record",
                "cannot determine",
                "not available",
                "does not contain",
                "no information",
            )
            admitted_insufficient = any(p in ans_lower for p in insufficient_phrases)

            if item.get("expect_insufficient"):
                passed = admitted_insufficient
            else:
                passed = bool(res["answer"]) and (
                    not item["expect_citations"] or len(res["citations"]) > 0
                )
                if item["expect_sql"]:
                    passed = passed and res["sql_results"] > 0

            eval_results.append({
                "category": item["category"],
                "question": item["question"],
                "passed": passed,
                "elapsed_s": elapsed,
                "doc_chunks": res["document_results"],
                "sql_rows": res["sql_results"],
                "citations_count": len(res["citations"]),
                "sample_citations": res["citations"][:3],
                "answer_preview": res["answer"][:220].replace("\n", " "),
            })
        except Exception as err:
            eval_results.append({
                "category": item["category"],
                "question": item["question"],
                "passed": False,
                "error": str(err),
            })

    # Follow-up memory test
    try:
        t1 = ask_question("What was the gross and net payout for creator CR-208?")
        history = [
            {"role": "user", "content": "What was the gross and net payout for creator CR-208?"},
            {"role": "assistant", "content": t1["answer"]},
        ]
        t2 = ask_question("Who approved it?", history=history)
        eval_results.append({
            "category": "Follow-up conversation memory",
            "question": "Turn 2: Who approved it?",
            "passed": len(t2["citations"]) > 0 and t2["sql_results"] > 0,
            "doc_chunks": t2["document_results"],
            "sql_rows": t2["sql_results"],
            "citations_count": len(t2["citations"]),
            "sample_citations": t2["citations"][:3],
            "answer_preview": t2["answer"][:220].replace("\n", " "),
        })
    except Exception as err:
        eval_results.append({
            "category": "Follow-up conversation memory",
            "question": "Turn 2: Who approved it?",
            "passed": False,
            "error": str(err),
        })

    return eval_results


if __name__ == "__main__":
    print("=== 1. UNIT & SECURITY CHECKS ===")
    unit_res = run_unit_and_security_checks()
    for r in unit_res:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"[{status}] {r['check']}: {r['detail']}")

    print("\n=== 2. VECTOR SEARCH CHECKS ===")
    vec_res = run_vector_search_checks()
    for r in vec_res:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"[{status}] {r['check']}: {r['detail']}")

    print("\n=== 3. END-TO-END RAG EVALUATION ===")
    rag_res = run_rag_evaluation()
    for r in rag_res:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"[{status}] {r['category']} | docs={r.get('doc_chunks')} sql={r.get('sql_rows')} cites={r.get('citations_count')}")
        if not r["passed"]:
            print("   DETAIL:", json.dumps(r, ensure_ascii=False))

    total = len(unit_res) + len(vec_res) + len(rag_res)
    passed = sum(1 for r in (unit_res + vec_res + rag_res) if r["passed"])
    print(f"\nSUMMARY: {passed}/{total} checks passed.")
    if passed < total:
        sys.exit(1)
