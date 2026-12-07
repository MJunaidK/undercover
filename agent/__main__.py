"""Work claims from the command line.

uv run -m agent             works every waiting claim in claim id order
uv run -m agent CLM-1001    works one claim
"""

import sys
import uuid

from agent.api import request
from agent.claim import run


def main(argv: list[str]) -> int:
    """Work the claims named in argv, or every waiting claim, and print the results."""
    status = {c["claim_id"]: c["status"] for c in request("GET", "/api/claims").json()}
    if argv:
        claim_id = argv[0]
        if status.get(claim_id) != "waiting":
            print(
                f"{claim_id}: not a waiting claim ({status.get(claim_id, 'unknown')})"
            )
            return 1
        claim_ids = [claim_id]
    else:
        claim_ids = sorted(i for i, s in status.items() if s == "waiting")
    for claim_id in claim_ids:
        print(run(claim_id, f"{claim_id}-{uuid.uuid4().hex}"), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
