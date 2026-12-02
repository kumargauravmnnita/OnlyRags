from vector_store import store_chunks, search_chunks

# Three fake records for testing
sample_chunks = [
    {
        "text": "Creator CR-101 received a payout of 50000 INR.",
        "metadata": {
            "citation": "[SQL: payouts:PAY-101]",
            "source_type": "database",
            "chunk_id": "test-1"
        }
    },
    {
        "text": "Employee EMP-010 reported suspicious login activity.",
        "metadata": {
            "citation": "[LOG: auth_access.log:120]",
            "source_type": "log",
            "chunk_id": "test-2"
        }
    },
    {
        "text": "Creator CR-205 has a pending DMCA strike.",
        "metadata": {
            "citation": "[SQL: dmca_strikes:DMCA-205]",
            "source_type": "database",
            "chunk_id": "test-3"
        }
    }
]

# Store records
collection = store_chunks(sample_chunks)

# Search
print("\nSEARCHING FOR: suspicious login activity")

results = search_chunks("suspicious login activity", top_k=2)

for result in results:
    print("\nTEXT:", result["text"])
    print("CITATION:", result["metadata"]["citation"])
    print("DISTANCE:", result["distance"])