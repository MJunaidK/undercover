"""Work claims from the command line.

uv run -m agent               runs the queue agent on every waiting claim
uv run -m agent --cap 5       works at most five claims, and leaves the rest waiting
uv run -m agent CLM-1001      works one claim
"""

import argparse
import sys
import uuid

from agent.api import request
from agent.claim import run
from agent.queue_agent import run_queue


def positive_int(text: str) -> int:
    """Parse a whole number of at least 1."""
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def main(argv: list[str]) -> int:
    """Work one claim or the queue, print the results and return the exit code."""
    parser = argparse.ArgumentParser(prog="agent", description=__doc__)
    parser.add_argument("claim_id", nargs="?", help="work this one waiting claim")
    parser.add_argument(
        "--cap", type=positive_int, help="work at most this many claims"
    )
    args = parser.parse_args(argv)
    if args.claim_id and args.cap:
        parser.error("--cap is for a run of the queue, not for one claim")
    claims = request("GET", "/api/claims").json()
    status = {c["claim_id"]: c["status"] for c in claims}
    if args.claim_id:
        if status.get(args.claim_id) != "waiting":
            state = status.get(args.claim_id, "unknown")
            print(f"{args.claim_id}: not a waiting claim ({state})")
            return 1
        print(run(args.claim_id, f"{args.claim_id}-{uuid.uuid4().hex}"), flush=True)
        return 0
    waiting = sum(s == "waiting" for s in status.values())
    if not waiting:
        print("No waiting claims.")
        return 0
    summary = run_queue(min(args.cap or waiting, waiting))
    print(f"\nSummary\n{summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
