def split_text(
    text: str,
    chunk_size: int = 1800,
    overlap: int = 250
) -> list[dict]:
    """
    Split long text into smaller pieces.

    Prefer natural boundaries such as paragraphs,
    sentences and spaces.
    """

    if chunk_size <= 0:
        raise ValueError("Chunk size must be positive.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "Overlap must be non-negative and smaller than chunk size."
        )

    chunks = []
    start = 0

    while start < len(text):

        # Maximum allowed ending position
        hard_end = min(start + chunk_size, len(text))

        end = hard_end

        # Try to find a natural boundary in the last 30% of the chunk
        if hard_end < len(text):

            minimum_boundary = (
                start + int(chunk_size * 0.70)
            )

            separators = ["\n\n", "\n", ". ", " "]

            best_end = -1

            for separator in separators:

                position = text.rfind(
                    separator,
                    minimum_boundary,
                    hard_end
                )

                if position != -1:

                    candidate_end = position + len(separator)

                    if candidate_end > best_end:
                        best_end = candidate_end

            if best_end > start:
                end = best_end

        raw_chunk = text[start:end]

        # Remove unnecessary whitespace from chunk boundaries
        leading_spaces = len(raw_chunk) - len(raw_chunk.lstrip())
        chunk_text = raw_chunk.strip()

        if chunk_text:

            actual_start = start + leading_spaces
            actual_end = actual_start + len(chunk_text)

            chunks.append({
                "text": chunk_text,
                "char_start": actual_start,
                "char_end": actual_end
            })

        if end >= len(text):
            break

        # Move backwards slightly to preserve context
        next_start = end - overlap

        if next_start <= start:
            next_start = end

        start = next_start

    return chunks


def chunk_records(
    records: list[dict],
    chunk_size: int = 1800,
    overlap: int = 250
) -> list[dict]:
    """
    Convert extracted source records into chunks.

    Preserve all original metadata and citations.
    """

    result = []

    for record_number, record in enumerate(records):

        if not isinstance(record, dict):
            raise ValueError(
                f"Invalid record at position {record_number}"
            )

        text = record.get("text")

        if not isinstance(text, str):
            raise ValueError(
                f"Missing text in record {record_number}"
            )

        if not text.strip():
            continue

        metadata = record.get("metadata", {})

        if not isinstance(metadata, dict):
            raise ValueError(
                f"Invalid metadata in record {record_number}"
            )

        # Split the original record
        pieces = split_text(
            text,
            chunk_size=chunk_size,
            overlap=overlap
        )

        total_chunks = len(pieces)

        for index, piece in enumerate(pieces, start=1):

            # Copy original metadata instead of modifying it
            chunk_metadata = metadata.copy()

            # Create a unique identity for this chunk
            source_location = (
                metadata.get("locator")
                or metadata.get("page")
                or metadata.get("line_number")
                or metadata.get("email_id")
                or metadata.get("message_id")
                or "record"
            )

            chunk_metadata.update({
                "chunk_id": (
                    f"{metadata.get('source_type', 'unknown')}:"
                    f"{metadata.get('filename', 'unknown')}:"
                    f"{source_location}:chunk-{index}"
                ),
                "chunk_index": index,
                "chunk_count": total_chunks,
                "char_start": piece["char_start"],
                "char_end": piece["char_end"]
            })

            result.append({
                "text": piece["text"],
                "metadata": chunk_metadata
            })

    return result
