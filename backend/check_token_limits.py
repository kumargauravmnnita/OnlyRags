# Temporary File
# ChromaDB's default embedding model has a maximum input length of 256 tokens. 
# We are comparing four chunk configurations to avoid silently losing text during embedding.
# Our target is:
# Every chunk should contain fewer than 240 tokens.

from pathlib import Path
from tokenizers import Tokenizer
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

from ingestion import ingest_dataset
from chunker import chunk_records

# Load tokenizer
cache = Path.home() / ".cache" / "chroma" / "onnx_models" / "all-MiniLM-L6-v2"
tokenizer_files = list(cache.rglob("tokenizer.json"))

if not tokenizer_files:
    raise FileNotFoundError("Chroma tokenizer.json not found")

tokenizer = Tokenizer.from_file(str(tokenizer_files[0]))

print("MODEL TOKEN LIMIT:", DefaultEmbeddingFunction().max_tokens())

# Load all supported data except PDFs
records, summary = ingest_dataset()

print("\nTOTAL RECORDS:", len(records))
print("SOURCE SUMMARY:", summary["by_source"])

# Test different chunk sizes
for size, overlap in [(1800, 250), (900, 120), (800, 100), (700, 90)]:

    chunks = chunk_records(
        records,
        chunk_size=size,
        overlap=overlap
    )

    counts = [
        len(tokenizer.encode(chunk["text"]).ids)
        for chunk in chunks
    ]

    print("\n------------------------------")
    print("CHUNK SIZE:", size)
    print("OVERLAP:", overlap)
    print("TOTAL CHUNKS:", len(chunks))
    print("MAX TOKENS:", max(counts, default=0))
    print("CHUNKS ABOVE 240 TOKENS:", sum(x > 240 for x in counts))
    print("CHUNKS ABOVE MODEL LIMIT:", sum(x > 256 for x in counts))