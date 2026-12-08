"""Work the claims queue: `uv run -m agent [--cap 5] [CLM-1001 ...]`."""

import argparse
import sys

from dotenv import load_dotenv

from agent.api import get
from agent.queue_agent import run_queue

parser = argparse.ArgumentParser(prog="agent", description="Work the claims queue.")
parser.add_argument("claim_ids", nargs="*", help="work just these claims")
parser.add_argument("--cap", type=int, default=0, help="work at most this many claims")


def main(argv: list[str]) -> None:
    """Run the queue agent on the named claims, or the waiting ones up to the cap."""
    args = parser.parse_args(argv)
    waiting = sum(c["status"] == "waiting" for c in get("/claims"))
    cap = len(args.claim_ids) or min(args.cap or waiting, waiting)
    if cap == 0:
        print("No claims are waiting.")
        return
    print(run_queue(cap, args.claim_ids))


if __name__ == "__main__":
    load_dotenv(override=True)
    main(sys.argv[1:])
