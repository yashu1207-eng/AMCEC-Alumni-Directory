import sqlite3
import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

source = sqlite3.connect("alumni.db")
source.row_factory = sqlite3.Row

destination = psycopg2.connect(os.environ["DATABASE_URL"])

tables = {
    "alumni": [
        "id", "fullname", "usn", "branch", "graduation_year",
        "email", "phone", "company", "position", "password"
    ],
    "placements": [
        "id", "company", "job_role", "location", "salary",
        "eligibility", "description"
    ],
    "applications": [
        "id", "alumni_id", "placement_id", "applied_at", "status"
    ],
    "events": [
        "id", "title", "description", "event_date", "location"
    ],
    "announcements": [
        "id", "title", "content", "created_at"
    ]
}

try:
    with destination.cursor() as cursor:
        for table, columns in tables.items():
            rows = source.execute(
                f"SELECT {', '.join(columns)} FROM {table}"
            ).fetchall()

            if rows:
                column_names = ", ".join(columns)
                placeholders = ", ".join(["%s"] * len(columns))
                query = f"""
                    INSERT INTO {table} ({column_names})
                    VALUES ({placeholders})
                    ON CONFLICT (id) DO NOTHING
                """
                cursor.executemany(query, [tuple(row) for row in rows])

            print(f"{table}: {len(rows)} source records processed")

            cursor.execute(
                f"""
                SELECT setval(
                    pg_get_serial_sequence('{table}', 'id'),
                    COALESCE(MAX(id), 1),
                    MAX(id) IS NOT NULL
                )
                FROM {table}
                """
            )

    destination.commit()
    print("Data transfer completed successfully.")

except Exception:
    destination.rollback()
    raise

finally:
    source.close()
    destination.close()
