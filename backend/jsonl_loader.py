
import json
from pathlib import Path


def load_jsonl(file_path: str | Path) -> list[dict]:
    """
    Read a JSONL file one line at a time.

    Preserve the original line number for citations.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    if path.suffix.lower() != ".json":
        raise ValueError("Expected a .json file.")

    records = []

    with open(path, "r", encoding="utf-8") as file:

        for line_number, line in enumerate(file, start=1):

            # Ignore empty lines
            if not line.strip():
                continue

            try:
                record = json.loads(line)

            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid JSON at line {line_number} "
                    f"in {path.name}: {error}"
                ) from error

            if not isinstance(record, dict):
                raise ValueError(
                    f"Expected a JSON object at line {line_number}"
                )

            # Convert the complete record into searchable text
            searchable_text = "\n".join(
                f"{key}: {value}"
                for key, value in record.items()
            )

            records.append({
                "text": searchable_text,

                "metadata": {
                    "source_type": "log",
                    "format": "jsonl",
                    "filename": path.name,
                    "line_number": line_number,
                    "timestamp": record.get("timestamp_utc"),
                    "action": record.get("action"),
                    "resource": record.get("resource"),
                    "status": record.get("status"),
                    "citation": (
                        f"[LOG: {path.name}:{line_number}]"
                    )
                }
            })

    return records
