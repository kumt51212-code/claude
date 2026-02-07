"""SQLite database setup and models."""

import sqlite3
import os

DB_PATH = os.environ.get("KEROSENE_DB_PATH", "kerosene.db")

# Shared connection for :memory: databases (used in tests)
_shared_connection: sqlite3.Connection | None = None


class _NonClosingConnectionProxy:
    """Proxy that delegates everything to a real connection but no-ops close()."""

    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def close(self) -> None:
        pass  # no-op for shared connections

    def __getattr__(self, name: str):
        return getattr(self._conn, name)


def get_connection() -> sqlite3.Connection:
    global _shared_connection
    if DB_PATH == ":memory:":
        if _shared_connection is None:
            _shared_connection = sqlite3.connect(":memory:", check_same_thread=False)
            _shared_connection.row_factory = sqlite3.Row
            _shared_connection.execute("PRAGMA foreign_keys=ON")
        return _NonClosingConnectionProxy(_shared_connection)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def reset_shared_connection() -> None:
    """Reset the shared in-memory connection (for tests)."""
    global _shared_connection
    if _shared_connection is not None:
        try:
            _shared_connection.close()
        except Exception:
            pass
    _shared_connection = None


def init_db() -> None:
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            address TEXT NOT NULL,
            phone TEXT,
            tank_capacity_liters REAL NOT NULL DEFAULT 90.0,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS deliveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            delivery_date TEXT NOT NULL,
            quantity_liters REAL NOT NULL,
            notes TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS temperature_cache (
            date TEXT PRIMARY KEY,
            avg_temp REAL NOT NULL,
            min_temp REAL NOT NULL,
            max_temp REAL NOT NULL,
            fetched_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            alert_type TEXT NOT NULL,
            message TEXT NOT NULL,
            estimated_empty_date TEXT,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
        );
    """)
    conn.commit()
    if DB_PATH != ":memory:":
        conn.close()
