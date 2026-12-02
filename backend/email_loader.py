import json
from pathlib import Path

def load_emails(file_path: str | Path) -> list[dict]:
    """
    Read emails from emails.json.

    Each email becomes one separate record with
    its original email ID and thread information.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"Email file not found: {path}")

    if path.suffix.lower() != ".json":
        raise ValueError("Expected a JSON file.")

    # Read the JSON file
    with open(path, "r", encoding="utf-8") as file:
        emails = json.load(file)

    if not isinstance(emails, list):
        raise ValueError("Expected a list of email records.")

    records = []

    for email in emails:

        if not isinstance(email, dict):
            raise ValueError("Invalid email record.")

        email_id = email.get("email_id")

        if not email_id:
            raise ValueError("Email is missing its email_id.")

        # Extract important email fields
        thread_id = email.get("thread_id", "")
        timestamp = email.get("timestamp_utc", "")
        sender = email.get("sender", "")
        recipients = email.get("recipients") or []
        cc = email.get("cc") or []
        subject = email.get("subject", "")
        body = email.get("body", "") or ""
        attachments = email.get("attachments") or []

        # Convert recipients and CC into readable text
        recipients_text = ", ".join(map(str, recipients))
        cc_text = ", ".join(map(str, cc))

        # Convert attachment information into readable text
        attachments_text = json.dumps(
            attachments,
            ensure_ascii=False
        )

        # Combine email information into searchable text
        text = f"""
Email ID: {email_id}
Thread ID: {thread_id}
Timestamp: {timestamp}
From: {sender}
To: {recipients_text}
CC: {cc_text}
Subject: {subject}

Email Body:
{body}

Attachments:
{attachments_text}
""".strip()

        # Preserve original source information
        records.append({
            "text": text,

            "metadata": {
                "source_type": "email",
                "format": "json",
                "filename": path.name,
                "email_id": email_id,
                "thread_id": thread_id,
                "timestamp": timestamp,
                "sender": sender,
                "recipients": recipients,
                "subject": subject,
                "attachments": attachments,
                "citation": f"[EMAIL: {email_id}]"
            }
        })

    return records
