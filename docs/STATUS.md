# Status

Phases 1 and 2 of the pilot plan (`docs/PLAN.md`) are built: the data store, the read API and the write operations with the claim rules. The agent and the dashboard are still the hello-world skeleton.

## Built

- `backend/`: FastAPI and SQLite. On startup it creates the tables and seeds them from `data/`. Seeding never overwrites a row, so a restart keeps a claim's status. All 25 claims start as `waiting`. The database is `backend/undercover.db`, git-ignored; set `DATABASE_PATH` to use another file.
- Read operations: `list_claims`, `get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `get_instructions`, `list_handlers`, plus `health`.
- `get_customer` returns the name, customer since date and claim history. Contact details and date of birth are not served, as no one needs them to decide a claim.
- Write operations: `start_claim`, `add_step`, `decide_claim`, `pay_claim`, `sign_off_claim` and `fail_claim`. A claim moves `waiting`, `in_progress`, then `decided`. An approval over the $1,000 limit (`payout_approval_limit` in `data/company.json`) moves to `awaiting_signoff`, and `pay_claim` is blocked for it whatever the amount. `sign_off_claim` by one of the three handlers pays it and decides it.
- A failed run goes back to `waiting` with its failure message and its steps kept (`fail_claim`); `start_claim` clears the message.
- `backend/instructions.md`: the agent's instructions, served by `get_instructions`.
- `agent/` and `dashboard/`: the skeleton from the start, unchanged.

## Run

- `uv sync` and `npm install` once.
- `npm run dev` starts the backend on http://localhost:8000 and the dashboard on http://localhost:5173. Interactive API docs are at http://localhost:8000/docs.
- `npm run check` runs every check. `uv run pytest` runs the Python tests alone.

## Rules the tests hold

- Every API operation has an `operation_id`, a one-line docstring and no optional inputs.
- A payment over the limit is refused until a handler signs off, a payment must equal the approved payout, and a claim can be paid once.
- No code in `backend/` or `agent/` reads the handlers' answer key in `data/`.
