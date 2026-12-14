
import json
import sqlite3

from pathlib import Path
from typing import Any


class EventBuffer:

    def __init__(self, database_path: str):
        path = Path(database_path)

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.connection = sqlite3.connect(path)

        self.connection.row_factory = sqlite3.Row

        self.connection.execute(
            "PRAGMA journal_mode=WAL"
        )

        self.connection.execute(
            "PRAGMA synchronous=FULL"
        )

        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS buffered_events (
                buffer_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_json TEXT NOT NULL,
                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        self.connection.commit()

    def add(self, event: dict[str, Any]) -> None:
        self.add_many([event])

    def add_many(
        self,
        events: list[dict[str, Any]],
    ) -> None:

        with self.connection:
            self.connection.executemany(
                """
                INSERT INTO buffered_events (
                    event_json
                )
                VALUES (?)
                """,
                [
                    (json.dumps(event),)
                    for event in events
                ],
            )

    def peek(
        self,
        limit: int = 100,
    ) -> list[dict[str, Any]]:

        rows = self.connection.execute(
            """
            SELECT buffer_id, event_json
            FROM buffered_events
            ORDER BY buffer_id
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

        return [
            {
                "buffer_id": row["buffer_id"],
                "event": json.loads(
                    row["event_json"]
                ),
            }
            for row in rows
        ]

    def remove(
        self,
        buffer_ids: list[int],
    ) -> None:

        if not buffer_ids:
            return

        with self.connection:
            self.connection.executemany(
                """
                DELETE FROM buffered_events
                WHERE buffer_id = ?
                """,
                [(item,) for item in buffer_ids],
            )

    def count(self) -> int:
        row = self.connection.execute(
            """
            SELECT COUNT(*) AS total
            FROM buffered_events
            """
        ).fetchone()

        return row["total"]

    def close(self) -> None:
        self.connection.close()
