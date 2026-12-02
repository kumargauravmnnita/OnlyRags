from ingestion import ingest_dataset
from chunker import chunk_records
from vector_store import store_chunks


def build_index():

    print("\n========== STEP 1: LOADING DATA ==========\n")

    records, summary = ingest_dataset()

    print("\nTotal records:", summary["total_records"])

    print("\n========== STEP 2: CREATING CHUNKS ==========\n")

    chunks = chunk_records(
        records,
        chunk_size=1800,
        overlap=250
    )

    print("Total chunks:", len(chunks))

    print("\n========== STEP 3: STORING IN CHROMADB ==========\n")

    collection = store_chunks(
        chunks,
        batch_size=256
    )

    print("\n========== INDEXING COMPLETE ==========")

    print("Original records:", len(records))
    print("Total chunks:", len(chunks))
    print("Stored vectors:", collection.count())


if __name__ == "__main__":
    build_index()