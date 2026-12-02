import re
from pathlib import Path


def load_log(file_path: str | Path) -> list[dict]:
    """
    Read a log file line by line.

    Preserve original line numbers and extract useful IDs,
    timestamps, IP addresses and key-value fields.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"Log file not found: {path}")

    if path.suffix.lower() != ".log":
        raise ValueError("The provided file is not a .log file.")

    records = []

    # Patterns to identify useful information
    employee_pattern = r"\bEMP-\d+\b"
    creator_pattern = r"\bCR-\d+\b"

    ip_pattern = (
        r"\b(?:\d{1,3}\.){3}\d{1,3}\b"
    )

    key_value_pattern = (
        r"\b([A-Za-z_][A-Za-z0-9_]*)=([^\s]+)"
    )

    timestamp_pattern = (
        r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z"
    )

    with open(
        path,
        "r",
        encoding="utf-8",
        errors="replace"
    ) as file:

        for line_number, line in enumerate(file, start=1):

            raw_line = line.strip()

            # Ignore empty lines
            if not raw_line:
                continue

            # Extract timestamp if present at the beginning
            timestamp_match = re.search(
                timestamp_pattern,
                raw_line
            )

            timestamp = (
                timestamp_match.group(0)
                if timestamp_match
                else None
            )

            # Extract employee IDs
            employee_ids = list(
                dict.fromkeys(
                    re.findall(employee_pattern, raw_line)
                )
            )

            # Extract creator IDs
            creator_ids = list(
                dict.fromkeys(
                    re.findall(creator_pattern, raw_line)
                )
            )

            # Extract IP addresses
            ip_addresses = list(
                dict.fromkeys(
                    re.findall(ip_pattern, raw_line)
                )
            )

            # Extract key-value pairs
            fields = dict(
                re.findall(key_value_pattern, raw_line)
            )

            # Include parsed information in searchable text
            searchable_text = f"""
Log File: {path.name}
Line Number: {line_number}
Timestamp: {timestamp or "Not available"}
Employee IDs: {", ".join(employee_ids)}
Creator IDs: {", ".join(creator_ids)}

Original Log:
{raw_line}
""".strip()

            records.append({
                "text": searchable_text,

                "metadata": {
                    "source_type": "log",
                    "format": "log",
                    "filename": path.name,
                    "line_number": line_number,
                    "timestamp": timestamp,
                    "employee_ids": employee_ids,
                    "creator_ids": creator_ids,
                    "ip_addresses": ip_addresses,
                    "fields": fields,
                    "citation": (
                        f"[LOG: {path.name}:{line_number}]"
                    )
                }
            })

    if not records:
        raise ValueError(
            f"No log records found in {path.name}"
        )

    return records
