"""The UnderCover database: the connection, the schema and the status table."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

DEFAULT_PATH = Path(__file__).parent / "undercover.db"

SCHEMA = """
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    status TEXT NOT NULL,
    failures INTEGER NOT NULL DEFAULT 0,
    data TEXT NOT NULL
);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE plans (plan TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE add_ons (add_on TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE handlers (handler_id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE decisions (
    claim_id TEXT PRIMARY KEY,
    outcome TEXT NOT NULL,
    payout REAL NOT NULL,
    reasons TEXT NOT NULL,
    policy_section TEXT NOT NULL,
    decided_at TEXT NOT NULL
);
CREATE TABLE payments (
    claim_id TEXT PRIMARY KEY,
    amount REAL NOT NULL,
    signed_off_by TEXT,
    paid_at TEXT NOT NULL
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    content TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE TABLE runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    cap INTEGER NOT NULL,
    status TEXT NOT NULL,
    summary TEXT NOT NULL,
    todos TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT
);
"""

# Each workflow move: the statuses a claim may be in, and the status it leaves.
MOVES: dict[str, tuple[set[str], str]] = {
    "start": ({"waiting", "in_progress"}, "in_progress"),
    "decide": ({"in_progress"}, "decided"),
    "approve over the limit": ({"in_progress"}, "waiting_for_sign_off"),
    "sign off": ({"waiting_for_sign_off"}, "decided"),
    "release": ({"in_progress"}, "waiting"),
    "hand over": ({"in_progress"}, "needs_handler"),
}

# A claim that fails this many times is left for a handler.
MAX_ATTEMPTS = 2

STATUS_WORDS = {
    "waiting": "waiting",
    "in_progress": "in progress",
    "waiting_for_sign_off": "waiting for sign-off",
    "decided": "decided",
    "needs_handler": "left for a handler",
}


def path() -> Path:
    """Return the database's path, from UNDERCOVER_DB if it's set."""
    return Path(os.getenv("UNDERCOVER_DB", str(DEFAULT_PATH)))


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the database, committing on success and rolling back on an error."""
    # Writes take the lock up front, so requests that race wait for each other.
    connection = sqlite3.connect(
        path(), isolation_level="IMMEDIATE", check_same_thread=False
    )
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()
