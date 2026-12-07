"""The SQLite store, seeded from data/ on startup."""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent
DATA_DIR = BACKEND_DIR.parent / "data"
DEFAULT_DATABASE = BACKEND_DIR / "undercover.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (
    plan TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policies (
    policy_id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS handlers (
    handler_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    claim_type TEXT NOT NULL,
    submitted_on TEXT NOT NULL,
    incident_date TEXT NOT NULL,
    incident_location TEXT NOT NULL,
    summary TEXT NOT NULL,
    story TEXT NOT NULL,
    amount_claimed REAL NOT NULL,
    items TEXT NOT NULL,
    documents TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting'
        CHECK (status IN (
            'waiting', 'in_progress', 'awaiting_signoff', 'decided', 'left_for_handler'
        )),
    failure TEXT,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    outcome TEXT,
    payout REAL,
    reason TEXT,
    policy_section TEXT,
    decided_at TEXT,
    paid_amount REAL,
    paid_at TEXT,
    signed_off_by TEXT,
    signed_off_by_name TEXT,
    signed_off_at TEXT
);
CREATE TABLE IF NOT EXISTS steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims (claim_id),
    at TEXT NOT NULL,
    tool TEXT NOT NULL,
    input TEXT NOT NULL,
    output TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    cap INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    todos TEXT NOT NULL DEFAULT '[]',
    summary TEXT
);
"""

INSERT_CLAIM = """
INSERT OR IGNORE INTO claims (
    claim_id, policy_id, customer_id, claim_type, submitted_on, incident_date,
    incident_location, summary, story, amount_claimed, items, documents
) VALUES (
    :claim_id, :policy_id, :customer_id, :claim_type, :submitted_on, :incident_date,
    :incident_location, :summary, :story, :amount_claimed, :items, :documents
)
"""


def database_path() -> Path:
    """Return the database file, from DATABASE_PATH if set."""
    return Path(os.environ.get("DATABASE_PATH", DEFAULT_DATABASE))


def load_json(name: str) -> Any:
    """Read one JSON file from data/."""
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def connect() -> sqlite3.Connection:
    """Open a connection that returns rows by column name."""
    conn = sqlite3.connect(database_path(), timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def read() -> Iterator[sqlite3.Connection]:
    """Open a connection for reading."""
    with closing(connect()) as conn:
        yield conn


@contextmanager
def write() -> Iterator[sqlite3.Connection]:
    """Open a connection in a transaction that commits, or rolls back on error."""
    with closing(connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")


def init_db() -> None:
    """Create the tables and add any seed rows that are missing."""
    with closing(connect()) as conn:
        conn.executescript(SCHEMA)
    with write() as db:
        seed(db)


def reset_db() -> None:
    """Empty the database and seed it again from data/."""
    with closing(connect()) as conn:
        tables = conn.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        for table in tables:
            conn.execute(f'DROP TABLE "{table["name"]}"')
    init_db()


def seed(db: sqlite3.Connection) -> None:
    """Insert the rows from data/ that the database does not have yet."""
    for plan in load_json("plans.json")["plans"]:
        db.execute(
            "INSERT OR IGNORE INTO plans (plan, data) VALUES (?, ?)",
            (plan["plan"], json.dumps(plan)),
        )
    for policy in load_json("policies.json"):
        db.execute(
            "INSERT OR IGNORE INTO policies (policy_id, data) VALUES (?, ?)",
            (policy["policy_id"], json.dumps(policy)),
        )
    for customer in load_json("customers.json"):
        db.execute(
            "INSERT OR IGNORE INTO customers (customer_id, name, data) "
            "VALUES (?, ?, ?)",
            (customer["customer_id"], customer["name"], json.dumps(customer)),
        )
    for handler in load_json("handlers.json"):
        db.execute(
            "INSERT OR IGNORE INTO handlers (handler_id, name, role) VALUES (?, ?, ?)",
            (handler["handler_id"], handler["name"], handler["role"]),
        )
    for claim in load_json("claims.json"):
        db.execute(
            INSERT_CLAIM,
            {
                **claim,
                "items": json.dumps(claim["items"]),
                "documents": json.dumps(claim["documents"]),
            },
        )
