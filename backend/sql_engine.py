import copy
import os
import re
import sqlite3
import threading
from pathlib import Path

# Locate the SQLite database (supports MWI_DATASET_DIR override for deployment)
_DATASET_ROOT = Path(
    os.getenv(
        "MWI_DATASET_DIR",
        str(Path(__file__).resolve().parents[2] / "mwi_dataset"),
    )
)
DB_PATH = _DATASET_ROOT / "database" / "mwi_enterprise.db"

# Primary keys of our database tables
PRIMARY_KEYS = {
    "agencies": "agency_id",
    "channel_status": "creator_id",
    "creators": "creator_id",
    "dmca_strikes": "strike_id",
    "employees": "emp_id",
    "fraud_overrides": "override_id",
    "incidents": "incident_id",
    "payouts": "payout_id",
    "projects": "project_id",
    "role_permissions": "perm_id",
    "transactions": "txn_id",
}


def get_connection():
    """Open SQLite in read-only mode."""

    if not DB_PATH.is_file():
        raise FileNotFoundError(
            f"Database not found: {DB_PATH}"
        )

    connection = sqlite3.connect(
        f"{DB_PATH.as_uri()}?mode=ro",
        uri=True
    )

    connection.row_factory = sqlite3.Row

    # Extra protection against accidental writes
    connection.execute("PRAGMA query_only = ON")

    return connection


_schema_lock = threading.Lock()
_schema_cache: dict[str, dict] = {}


def clear_schema_cache():
    """Clear the cached SQLite schema."""
    with _schema_lock:
        _schema_cache.clear()


def get_schema():
    """Return all tables, columns and primary keys (cached per DB path)."""
    cache_key = str(DB_PATH)
    with _schema_lock:
        if cache_key in _schema_cache:
            return copy.deepcopy(_schema_cache[cache_key])

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """)

        schema = {}

        for (table_name,) in cursor.fetchall():

            cursor.execute(
                f'PRAGMA table_info("{table_name}")'
            )

            columns = []

            for column in cursor.fetchall():
                columns.append({
                    "name": column[1],
                    "type": column[2],
                    "is_primary_key": bool(column[5])
                })

            schema[table_name] = columns

        with _schema_lock:
            _schema_cache[cache_key] = copy.deepcopy(schema)

        return schema

    finally:
        connection.close()


def execute_readonly_query(
    sql: str,
    params: tuple = (),
    max_rows: int = 100
):
    """
    Execute a read-only SELECT query.

    SQL queries should select primary keys using aliases
    like cite_payouts or cite_creators.

    These aliases are converted into source citations.
    """

    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("SQL query cannot be empty")

    if max_rows < 1:
        raise ValueError("max_rows must be at least 1")

    # Ignore leading SQL comments when checking the query
    cleaned_sql = re.sub(
        r"\A(?:\s|--[^\n]*\n|/\*.*?\*/)*",
        "",
        sql,
        flags=re.DOTALL
    )

    # Only SELECT and WITH queries are allowed
    if not re.match(
        r"^(SELECT|WITH)\b",
        cleaned_sql,
        flags=re.IGNORECASE
    ):
        raise ValueError(
            "Only SELECT queries are allowed"
        )

    # Reject dangerous SQLite operations even inside subqueries/CTEs
    if re.search(
        r"\b(ATTACH|DETACH|PRAGMA|VACUUM|REINDEX|INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|load_extension)\b",
        cleaned_sql,
        flags=re.IGNORECASE,
    ):
        raise ValueError(
            "Unsafe SQL keyword detected; only read-only SELECT queries are allowed"
        )

    connection = get_connection()

    try:
        cursor = connection.cursor()

        # Parameters are passed separately to prevent
        # user input from becoming executable SQL.
        cursor.execute(sql, params)

        raw_rows = cursor.fetchmany(max_rows + 1)

        truncated = len(raw_rows) > max_rows
        raw_rows = raw_rows[:max_rows]

        results = []

        for raw_row in raw_rows:

            row = dict(raw_row)

            citations = []

            # Look for primary-key aliases
            for table_name in PRIMARY_KEYS:

                alias = f"cite_{table_name}"

                if alias in row and row[alias] is not None:

                    citations.append(
                        f"[SQL: {table_name}:{row[alias]}]"
                    )

            # Remove internal citation aliases from displayed data
            data = {
                key: value
                for key, value in row.items()
                if not key.startswith("cite_")
            }

            results.append({
                "data": data,
                "citations": citations
            })

        return {
            "rows": results,
            "row_count": len(results),
            "truncated": truncated
        }

    finally:
        connection.close()