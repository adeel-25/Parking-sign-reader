import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "campus_directory.db"


def create_database():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS departments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                department TEXT NOT NULL,
                room TEXT NOT NULL,
                building TEXT NOT NULL,
                UNIQUE(department, room, building)
            )
        """)

    print("Campus directory database created successfully.")
    print(f"Database location: {DB_PATH}")


if __name__ == "__main__":
    create_database()