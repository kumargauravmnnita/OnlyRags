import json
from pathlib import Path


def read_json_list(file_path: str | Path) -> list:
    """Read a JSON file containing a list of records."""

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError(f"Expected a list in {path.name}")

    return data


def load_slack(
    messages_path: str | Path,
    channels_path: str | Path,
    users_path: str | Path
) -> list[dict]:
    """
    Load Slack messages and enrich them with channel and user details.

    Each message remains a separate record with its original ID.
    """

    messages = read_json_list(messages_path)
    channels = read_json_list(channels_path)
    users = read_json_list(users_path)

    # Create dictionaries for quick ID-based lookups
    channels_by_id = {
        channel["channel_id"]: channel
        for channel in channels
        if channel.get("channel_id")
    }

    users_by_id = {
        user["user_id"]: user
        for user in users
        if user.get("user_id")
    }

    records = []

    for message in messages:

        if not isinstance(message, dict):
            raise ValueError("Invalid Slack message record.")

        message_id = message.get("message_id")

        if not message_id:
            raise ValueError("Slack message is missing message_id.")

        channel_id = message.get("channel_id", "")
        user_id = message.get("user_id", "")

        # Find related channel and user information
        channel = channels_by_id.get(channel_id, {})
        user = users_by_id.get(user_id, {})

        # Prefer information stored in the message,
        # otherwise use the corresponding lookup file
        channel_name = (
            message.get("channel_name")
            or channel.get("channel_name")
            or channel.get("name")
            or ""
        )

        user_name = (
            user.get("name")
            or user.get("display_name")
            or user_id
        )

        emp_id = (
            message.get("emp_id")
            or user.get("emp_id")
            or ""
        )

        timestamp = message.get("timestamp_utc", "")
        thread_ts = message.get("thread_ts", "")
        message_text = message.get("text", "") or ""

        # Create searchable text
        text = f"""
Slack Message ID: {message_id}
Channel: {channel_name}
Channel Topic: {channel.get("topic", "")}
Channel Purpose: {channel.get("purpose", "")}
User: {user_name}
Employee ID: {emp_id}
User Role: {user.get("role", "")}
Department: {user.get("department", "")}
Timestamp: {timestamp}
Thread Timestamp: {thread_ts}
Is Thread Reply: {message.get("is_thread_reply", False)}

Message:
{message_text}
""".strip()

        # Preserve original source information
        records.append({
            "text": text,

            "metadata": {
                "source_type": "slack",
                "format": "json",
                "filename": Path(messages_path).name,

                "message_id": message_id,
                "channel_id": channel_id,
                "channel_name": channel_name,

                "user_id": user_id,
                "user_name": user_name,
                "emp_id": emp_id,

                "timestamp": timestamp,
                "thread_ts": thread_ts,
                "is_thread_reply": message.get(
                    "is_thread_reply", False
                ),

                "is_private": channel.get("is_private"),
                "role": user.get("role"),
                "department": user.get("department"),

                "citation": f"[SLACK: {message_id}]"
            }
        })

    return records
