import sqlite3
from pathlib import Path

# Find the dataset database
db_path = (
    Path(__file__).resolve().parents[2]
    / "mwi_dataset"
    / "database"
    / "mwi_enterprise.db"
)

print("DATABASE:", db_path)

# Open database in read-only mode
connection = sqlite3.connect(
    f"{db_path.as_uri()}?mode=ro",
    uri=True
)

cursor = connection.cursor()

# Get all table names
cursor.execute("""
    SELECT name
    FROM sqlite_master
    WHERE type = 'table'
    ORDER BY name
""")

tables = cursor.fetchall()

print("\nTOTAL TABLES:", len(tables))

for (table_name,) in tables:

    print("\n" + "=" * 45)
    print("TABLE:", table_name)

    # Get column information
    cursor.execute(f'PRAGMA table_info("{table_name}")')

    columns = cursor.fetchall()

    for column in columns:
        print(
            "Column:", column[1],
            "| Type:", column[2],
            "| Primary Key:", bool(column[5])
        )

    # Get row count
    cursor.execute(f'SELECT COUNT(*) FROM "{table_name}"')

    print("ROWS:", cursor.fetchone()[0])

connection.close()