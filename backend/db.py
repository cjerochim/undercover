"""The UnderCover database: connection, schema, workflow and shared helpers."""

import json
import os
import sqlite3
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, HTTPException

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

Status = Literal[
    "waiting", "in_progress", "waiting_for_sign_off", "decided", "needs_handler"
]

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
def connect() -> Generator[sqlite3.Connection]:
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


def database() -> Iterator[sqlite3.Connection]:
    """Give each request its own connection."""
    with connect() as connection:
        yield connection


Db = Annotated[sqlite3.Connection, Depends(database)]


def record(connection: sqlite3.Connection, query: str, key: str) -> dict[str, Any]:
    """Return the JSON record a query finds by its key, or raise a 404."""
    found = connection.execute(query, (key,)).fetchone()
    if found is None:
        raise HTTPException(404, f"{key} not found")
    return json.loads(found["data"])


def money(amount: float) -> str:
    """Format an amount in US dollars, such as $1,250.00."""
    return f"${amount:,.2f}"


def now() -> str:
    """Return the time now in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def status_of(connection: sqlite3.Connection, claim_id: str) -> Status:
    """Return a claim's status, or raise a 404."""
    found = connection.execute(
        "SELECT status FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if found is None:
        raise HTTPException(404, f"{claim_id} not found")
    return found["status"]


def moved(connection: sqlite3.Connection, claim_id: str, action: str) -> bool:
    """Move a claim along the workflow if its status allows, in one statement."""
    needs, leaves = MOVES[action]
    return (
        connection.execute(
            "UPDATE claims SET status = ? WHERE claim_id = ?"
            " AND status IN (SELECT value FROM json_each(?))",
            (leaves, claim_id, json.dumps(sorted(needs))),
        ).rowcount
        > 0
    )


def refusal(
    connection: sqlite3.Connection, claim_id: str, action: str
) -> HTTPException:
    """Explain why a claim can't make a move."""
    needs, _ = MOVES[action]
    status = STATUS_WORDS[status_of(connection, claim_id)]
    allowed = " or ".join(STATUS_WORDS[s] for s in sorted(needs))
    return HTTPException(
        409, f"{claim_id} is {status}; to {action} it must be {allowed}"
    )


def move(connection: sqlite3.Connection, claim_id: str, action: str) -> None:
    """Move a claim along the workflow, or raise a 409 if it can't make the move."""
    if not moved(connection, claim_id, action):
        raise refusal(connection, claim_id, action)
