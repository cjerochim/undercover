"""Work the claims queue: `uv run -m agent`, or `uv run -m agent CLM-1001 CLM-1003`."""

import sys

from agent.main import get, work_claim_once


def main(claim_ids: list[str]) -> None:
    """Work the named claims, or every waiting claim, one at a time."""
    queue = claim_ids or [
        c["claim_id"] for c in get("/claims") if c["status"] == "waiting"
    ]
    for claim_id in queue:
        print(work_claim_once(claim_id))


if __name__ == "__main__":
    main(sys.argv[1:])
