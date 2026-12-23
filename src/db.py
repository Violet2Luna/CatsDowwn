"""SQLite database handler for tracking downloaded images."""

import json
import logging
import sqlite3
from typing import Dict, List, Set

from .config import CONFIG


class DBHandler:
    def __init__(self):
        self.db_path = CONFIG["FILES"]["db"]
        self.db_path.parent.mkdir(exist_ok=True, parents=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._pending: List[tuple] = []
        self.setup_tables()
        self.optimize()

    def setup_tables(self):
        c = self.conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS images (
                id TEXT PRIMARY KEY,
                url TEXT,
                filename TEXT,
                json_data TEXT,
                downloaded BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("CREATE INDEX IF NOT EXISTS idx_url ON images(url)")
        self.conn.commit()

    def optimize(self):
        c = self.conn.cursor()
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA cache_size=-64000")
        c.execute("PRAGMA temp_store=MEMORY")

    def load_downloaded_urls(self) -> Set[str]:
        c = self.conn.cursor()
        c.execute("SELECT url FROM images WHERE downloaded = 1")
        return {row[0] for row in c.fetchall()}

    def add_pending(self, image_data: Dict, filename: str):
        self._pending.append((
            image_data.get("id"),
            image_data.get("url"),
            filename,
            json.dumps(image_data),
        ))
        if len(self._pending) >= CONFIG["DB_BATCH_SIZE"]:
            self.flush()

    def flush(self):
        if not self._pending:
            return
        try:
            c = self.conn.cursor()
            c.executemany(
                "INSERT OR REPLACE INTO images (id, url, filename, json_data, downloaded)"
                " VALUES (?, ?, ?, ?, 1)",
                self._pending,
            )
            self.conn.commit()
            self._pending.clear()
        except sqlite3.Error as e:
            logging.error(f"DB flush error: {e}")

    def close(self):
        self.flush()
        self.conn.close()
