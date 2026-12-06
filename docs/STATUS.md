# Status

Phase 1 of the pilot plan (`docs/PLAN.md`) is built: the data store and the read API. The agent and the dashboard are still the hello-world skeleton.

## Built

- `backend/`: FastAPI and SQLite. On startup it creates the tables and seeds them from `data/`. Seeding never overwrites a row, so a restart keeps a claim's status. All 25 claims start as `waiting`. The database is `backend/undercover.db`, git-ignored; set `DATABASE_PATH` to use another file.
- Read operations: `list_claims`, `get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `get_instructions`, `list_handlers`, plus `health`.
- `get_customer` returns the name, customer since date and claim history. Contact details and date of birth are not served, as no one needs them to decide a claim.
- `backend/instructions.md`: the agent's instructions, served by `get_instructions`.
- `agent/` and `dashboard/`: the skeleton from the start, unchanged.

## Run

- `uv sync` and `npm install` once.
- `npm run dev` starts the backend on http://localhost:8000 and the dashboard on http://localhost:5173. Interactive API docs are at http://localhost:8000/docs.
- `npm run check` runs every check. `uv run pytest` runs the Python tests alone.

## Rules the tests hold

- Every API operation has an `operation_id`, a one-line docstring and no optional inputs.
- No code in `backend/` or `agent/` reads the handlers' answer key in `data/`.
