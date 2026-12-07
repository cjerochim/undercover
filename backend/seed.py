"""Reset the database from UnderCover's records in data/: `uv run -m backend.seed`."""

import json
from pathlib import Path
from typing import Any

from backend import db

DATA = Path(__file__).parent.parent / "data"

INSERTS = {
    "claims": "INSERT INTO claims (claim_id, policy_id, customer_id, status, data)"
    " VALUES (:claim_id, :policy_id, :customer_id, 'waiting', :data)",
    "policies": "INSERT INTO policies VALUES (:policy_id, :data)",
    "customers": "INSERT INTO customers VALUES (:customer_id, :data)",
    "plans": "INSERT INTO plans VALUES (:plan, :data)",
    "add_ons": "INSERT INTO add_ons VALUES (:add_on, :data)",
    "handlers": "INSERT INTO handlers VALUES (:handler_id, :data)",
}


def load(name: str) -> Any:
    """Read one of the JSON files in data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def records() -> dict[str, list[dict[str, Any]]]:
    """Return the seed records for each table."""
    plans = load("plans.json")
    return {
        "claims": load("claims.json"),
        "policies": load("policies.json"),
        "customers": load("customers.json"),
        "plans": plans["plans"],
        "add_ons": plans["add_ons"],
        "handlers": load("handlers.json"),
    }


def seed() -> dict[str, int]:
    """Recreate the database from data/ and return the count for each table."""
    tables = records()
    db.path().unlink(missing_ok=True)
    with db.connect() as connection:
        connection.executescript(db.SCHEMA)
        for table, rows in tables.items():
            connection.executemany(
                INSERTS[table], [{**row, "data": json.dumps(row)} for row in rows]
            )
    return {table: len(rows) for table, rows in tables.items()}


def main() -> None:
    """Seed the database and say what went in."""
    counts = seed()
    print(
        "Seeded "
        + ", ".join(f"{n} {table.replace('_', '-')}" for table, n in counts.items())
    )


if __name__ == "__main__":
    main()
