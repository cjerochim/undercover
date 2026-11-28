"""Work the claims queue: `uv run -m agent`, or `uv run -m agent CLM-1001 CLM-1003`."""

import sys
from typing import Any
from uuid import uuid4

from agent.main import get, run


def line(claim: dict[str, Any]) -> str:
    """Sum up where a claim stands in one line."""
    decision = claim["decision"]
    outcome = (
        f"{decision['outcome']} ${decision['payout']:,.2f}"
        if decision
        else "no decision"
    )
    return f"{claim['claim_id']} {claim['status'].replace('_', ' ')}: {outcome}"


def main(claim_ids: list[str]) -> None:
    """Work the named claims, or every waiting claim, one at a time."""
    queue = claim_ids or [
        c["claim_id"] for c in get("/claims") if c["status"] == "waiting"
    ]
    for claim_id in queue:
        run(claim_id, uuid4().hex)
        claim = get(f"/claims/{claim_id}")
        print(claim if isinstance(claim, str) else line(claim))


if __name__ == "__main__":
    main(sys.argv[1:])
