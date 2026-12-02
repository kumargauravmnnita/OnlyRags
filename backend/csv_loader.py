import csv
from pathlib import Path


def load_csv(file_path: str | Path) -> list[dict]:
    """
    Read a CSV file and convert each row into a searchable record.

    Preserve the original CSV row's starting line number
    for source citations.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    if path.suffix.lower() != ".csv":
        raise ValueError("The provided file is not a CSV.")

    records = []

    with open(
        path,
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        if not reader.fieldnames:
            raise ValueError(f"CSV has no headers: {path.name}")

        # Read one row at a time
        while True:

            # Header is already consumed.
            # The next record starts after the current line.
            line_number = reader.line_num + 1

            try:
                row = next(reader)
            except StopIteration:
                break

            # Remove missing or extra-column entries
            row = {
                str(key): value
                for key, value in row.items()
                if key is not None and value is not None
            }

            # Ignore completely empty rows
            if not any(str(value).strip() for value in row.values()):
                continue

            # Convert the row into searchable text
            text = "\n".join(
                f"{key}: {value}"
                for key, value in row.items()
            )

            records.append({
                "text": text,

                "metadata": {
                    "source_type": "log",
                    "format": "csv",
                    "filename": path.name,
                    "line_number": line_number,

                    "timestamp": row.get("timestamp_utc"),
                    "txn_id": row.get("txn_id"),
                    "creator_id": row.get("creator_id"),
                    "event_type": row.get("event_type"),

                    "citation": (
                        f"[LOG: {path.name}:{line_number}]"
                    )
                }
            })

    return records
