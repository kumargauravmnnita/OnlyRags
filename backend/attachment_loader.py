import json
from pathlib import Path


def load_email_attachments(
    email_file_path: str | Path
) -> list[dict]:
    """
    Load text attachments and connect each one
    to its original email.
    """

    email_path = Path(email_file_path)

    if not email_path.is_file():
        raise FileNotFoundError(
            f"Email file not found: {email_path}"
        )

    attachment_dir = email_path.parent / "attachments"

    if not attachment_dir.is_dir():
        raise FileNotFoundError(
            f"Attachment folder not found: {attachment_dir}"
        )

    with open(email_path, "r", encoding="utf-8") as file:
        emails = json.load(file)

    if not isinstance(emails, list):
        raise ValueError("Expected a list of emails.")

    records = []

    for email in emails:

        email_id = email.get("email_id")

        if not email_id:
            raise ValueError("Email is missing its email_id.")

        attachments = email.get("attachments") or []

        for attachment_name in attachments:

            if not isinstance(attachment_name, str):
                raise ValueError("Invalid attachment filename.")

            # Prevent paths from escaping the attachment folder
            attachment_path = (
                attachment_dir / attachment_name
            ).resolve()

            if not attachment_path.is_relative_to(
                attachment_dir.resolve()
            ):
                raise ValueError("Invalid attachment path.")

            if not attachment_path.is_file():
                raise FileNotFoundError(
                    f"Attachment not found: {attachment_name}"
                )

            if attachment_path.suffix.lower() != ".txt":
                raise ValueError(
                    f"Unsupported attachment format: {attachment_name}"
                )

            attachment_text = attachment_path.read_text(
                encoding="utf-8-sig",
                errors="replace"
            ).strip()

            if not attachment_text:
                continue

            # Include parent email information for context
            searchable_text = f"""
Attachment: {attachment_name}

Parent Email ID: {email_id}
Thread ID: {email.get("thread_id", "")}
Sender: {email.get("sender", "")}
Subject: {email.get("subject", "")}
Timestamp: {email.get("timestamp_utc", "")}

Attachment Content:
{attachment_text}
""".strip()

            records.append({
                "text": searchable_text,

                "metadata": {
                    "source_type": "email_attachment",
                    "format": "txt",
                    "filename": attachment_name,
                    "email_id": email_id,
                    "thread_id": email.get("thread_id", ""),
                    "sender": email.get("sender", ""),
                    "subject": email.get("subject", ""),
                    "timestamp": email.get("timestamp_utc", ""),
                    "attachment_name": attachment_name,
                    "citation": f"[EMAIL: {email_id}]"
                }
            })

    return records
