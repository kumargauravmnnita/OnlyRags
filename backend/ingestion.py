from pathlib import Path
from collections import Counter

# from document_loader import load_pdf
from docx_loader import load_docx
from email_loader import load_emails
from attachment_loader import load_email_attachments
from slack_loader import load_slack
from jsonl_loader import load_jsonl
from csv_loader import load_csv
from log_loader import load_log
from text_loader import load_text_file


def ingest_dataset(
    dataset_path: str | Path | None = None
) -> tuple[list[dict], dict]:
    """
    Load all supported dataset sources and combine them
    into one collection of searchable records.

    SQLite is intentionally excluded. It will be handled
    separately using structured SQL retrieval.
    """

    # Find the dataset directory
    if dataset_path is None:
        root = Path(__file__).resolve().parents[2] / "mwi_dataset"
    else:
        root = Path(dataset_path).resolve()

    if not root.is_dir():
        raise FileNotFoundError(
            f"Dataset directory not found: {root}"
        )

    documents_dir = root / "documents"
    emails_dir = root / "emails"
    slack_dir = root / "slack"
    logs_dir = root / "logs"

    for folder in [
        documents_dir, emails_dir, slack_dir, logs_dir
    ]:
        if not folder.is_dir():
            raise FileNotFoundError(
                f"Required dataset folder not found: {folder}"
            )

    # All extracted records will be collected here
    all_records = []

    # Count records belonging to each source
    source_counts = Counter()

    # Track the original files we process
    processed_files = []

    def add_records(
        source_type: str,
        records: list[dict],
        source_files: list[Path]
    ):
        """Add records and ensure every record has a citation."""

        for record in records:

            metadata = record.setdefault("metadata", {})

            # Create grounded document citations where
            # the individual loader has not supplied one.
            if not metadata.get("citation"):

                filename = metadata.get("filename", "")

                locator = metadata.get("locator")

                if locator:
                    metadata["citation"] = (
                        f"[DOC: {filename}#{locator}]"
                    )
                elif filename:
                    metadata["citation"] = (
                        f"[DOC: {filename}]"
                    )

            # Never allow a record without a source reference
            if not metadata.get("citation"):
                raise ValueError(
                    f"Missing citation in {source_type} record"
                )

        all_records.extend(records)
        source_counts[source_type] += len(records)

        for path in source_files:
            processed_files.append(
                path.relative_to(root).as_posix()
            )

        print(
            f"Loaded {len(records):,} records "
            f"from {source_type}"
        )

    # -------------------------------------------------
    # 1. PDF DOCUMENTS
    # -------------------------------------------------

    # for path in sorted(documents_dir.glob("*.pdf")):

    #     records = load_pdf(path)

    #     add_records("PDF", records, [path])

    # -------------------------------------------------
    # 2. DOCX DOCUMENTS
    # -------------------------------------------------

    for path in sorted(documents_dir.glob("*.docx")):

        records = load_docx(path)

        add_records("DOCX", records, [path])

    # -------------------------------------------------
    # 3. TXT AND MARKDOWN DOCUMENTS
    # -------------------------------------------------

    text_files = sorted(
        list(documents_dir.glob("*.txt"))
        + list(documents_dir.glob("*.md"))
    )

    for path in text_files:

        records = load_text_file(path)

        add_records("TXT / Markdown", records, [path])

    # -------------------------------------------------
    # 4. EMAILS
    # -------------------------------------------------

    email_file = emails_dir / "emails.json"

    records = load_emails(email_file)

    add_records("Emails", records, [email_file])

    # -------------------------------------------------
    # 5. EMAIL ATTACHMENTS
    # -------------------------------------------------

    records = load_email_attachments(email_file)

    attachment_paths = [
        emails_dir / "attachments" / record["metadata"]["filename"]
        for record in records
    ]

    add_records(
        "Email Attachments",
        records,
        attachment_paths
    )

    # -------------------------------------------------
    # 6. SLACK
    # -------------------------------------------------

    slack_files = [
        slack_dir / "messages.json",
        slack_dir / "channels.json",
        slack_dir / "users.json"
    ]

    records = load_slack(*slack_files)

    add_records("Slack", records, slack_files)

    # -------------------------------------------------
    # 7. CLOUD ACL JSONL
    # -------------------------------------------------

    cloud_file = logs_dir / "cloud_acl_audit.json"

    records = load_jsonl(cloud_file)

    add_records("JSONL", records, [cloud_file])

    # -------------------------------------------------
    # 8. CSV FILES
    # -------------------------------------------------

    for path in sorted(logs_dir.glob("*.csv")):

        records = load_csv(path)

        add_records("CSV", records, [path])

    # -------------------------------------------------
    # 9. LOG FILES
    # -------------------------------------------------

    for path in sorted(logs_dir.glob("*.log")):

        records = load_log(path)

        add_records("LOG", records, [path])

    # -------------------------------------------------
    # 10. FINAL SUMMARY
    # -------------------------------------------------

    missing_citations = sum(
        1
        for record in all_records
        if not record.get("metadata", {}).get("citation")
    )

    summary = {
        "total_records": len(all_records),
        "by_source": dict(source_counts),
        "processed_files": len(processed_files),
        "missing_citations": missing_citations
    }

    return all_records, summary


if __name__ == "__main__":

    print("\nSTARTING DATASET INGESTION\n")

    records, summary = ingest_dataset()

    print("\n" + "=" * 55)
    print("DATASET INGESTION COMPLETE")
    print("=" * 55)

    print("\nTOTAL RECORDS:", summary["total_records"])

    print("\nRECORDS BY SOURCE:")

    for source, count in summary["by_source"].items():
        print(f"{source}: {count:,}")

    print("\nFILES PROCESSED:", summary["processed_files"])

    print(
        "RECORDS WITHOUT CITATIONS:",
        summary["missing_citations"]
    )

    print("\nSAMPLE CITATIONS:")

    for record in records[:5]:
        print(record["metadata"]["citation"])

    docx_record = next(
        (
            r for r in records
            if r["metadata"].get("format") == "docx"
        ),
        None
    )

    if docx_record:
        print(
            "\nSAMPLE DOCX CITATION:",
            docx_record["metadata"]["citation"]
        )

    print("\nINGESTION SUCCESSFUL!")
