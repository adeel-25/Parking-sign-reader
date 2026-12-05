import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "campus_directory.db"


def search_campus_directory(query: str):
    query = query.strip()

    with sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row

        if not query:
            results = conn.execute("""
                SELECT department, room, building
                FROM departments
                ORDER BY department COLLATE NOCASE,
                         building COLLATE NOCASE,
                         room
            """).fetchall()

            return [dict(row) for row in results]

        results = conn.execute("""
            SELECT department, room, building
            FROM departments
            WHERE department LIKE :contains
                OR room = :exact
                OR building LIKE :contains
            ORDER BY
                CASE
                    WHEN department = :exact COLLATE NOCASE THEN 1
                    WHEN room = :exact THEN 1
                    WHEN building = :exact COLLATE NOCASE THEN 1
                    WHEN department LIKE :starts THEN 2
                    WHEN department LIKE :word_starts THEN 3
                    WHEN department LIKE :contains THEN 4
                    WHEN building LIKE :starts THEN 5
                    ELSE 6
                END,
                department COLLATE NOCASE,
                building COLLATE NOCASE,
                room
        """, {
            "exact": query,
            "starts": f"{query}%",
            "word_starts": f"% {query}%",
            "contains": f"%{query}%"
        }).fetchall()

        return [dict(row) for row in results]