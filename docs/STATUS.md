# Status

Phases 1 to 5 of the pilot plan (`docs/PLAN.md`) are built: the data store, the read API, the write operations with the claim rules, the agent, and the dashboard with live steps, the instructions page and sign-off.

## Built

- `backend/`: FastAPI and SQLite. On startup it creates the tables and seeds them from `data/`. Seeding never overwrites a row, so a restart keeps a claim's status. All 25 claims start as `waiting`. The database is `backend/undercover.db`, git-ignored; set `DATABASE_PATH` to use another file.
- Read operations: `list_claims`, `get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `get_instructions`, `list_handlers`, plus `health`.
- `get_customer` returns the name, customer since date and claim history. Contact details and date of birth are not served, as no one needs them to decide a claim.
- Write operations: `start_claim`, `add_step`, `decide_claim`, `pay_claim`, `sign_off_claim` and `fail_claim`. A claim moves `waiting`, `in_progress`, then `decided`. An approval over the $1,000 limit (`payout_approval_limit` in `data/company.json`) moves to `awaiting_signoff`, and `pay_claim` is blocked for it whatever the amount. `sign_off_claim` by one of the three handlers pays it and decides it.
- A failed run goes back to `waiting` with its failure message and its steps kept (`fail_claim`); `start_claim` clears the message.
- `backend/instructions.md`: the agent's instructions, served by `get_instructions`.
- `agent/`: the UnderCover Agent, built with LangChain `create_agent` on OpenRouter (`openai/gpt-6-luna` at low reasoning effort, or the model in `MODEL_NAME`). `run(claim_id, thread_id)` loads the instructions from `get_instructions`, starts the claim, lets the model work it with six tools (`get_claim`, `get_policy`, `get_customer`, `get_policy_wording`, `decide_claim`, `pay_claim`), and records each tool call and result as a step. The model cannot start a claim, sign off or record steps and failures; the runner does the first and the last two, and only a handler signs off.
- A run is limited to 40 graph steps. If a run raises, hits the limit, ends with no decision, or approves a payout within the limit without paying it, the claim goes back to `waiting` with the failure message. An over-limit approval that is left unpaid is correct, not a failure.
- `dashboard/`: React, Vite and strict TypeScript with a typed API client (`src/api.ts`). The queue at `#/` lists every claim with customer, type, amount claimed and a status chip, with a count per status that also filters the list. A failed run shows in the alert color on the queue and on the claim. A claim at `#/claims/CLM-1001` shows the story, items, documents, policy, customer history and, once decided, the decision, payout, reason and policy section. While a claim is waiting, in progress or awaiting sign-off its page refreshes every two seconds and lists each step the agent took, with the time and what it did; refreshing stops once the claim is decided. A claim awaiting sign-off shows a handler picker and a Sign off button, which pays it and shows who signed and when. `#/instructions` shows the agent's instructions, read only. The look follows `docs/BRAND.md`, in light and dark mode.

## Run

- `uv sync` and `npm install` once.
- `npm run dev` starts the backend on http://localhost:8000 and the dashboard on http://localhost:5173. Interactive API docs are at http://localhost:8000/docs.
- The backend must be running for the agent. `uv run -m agent` works every waiting claim in claim id order and prints one line per claim. `uv run -m agent CLM-1001` works one claim, which must be waiting. Both need `OPENROUTER_API_KEY` in `.env`.
- `npm run check` runs every check. `uv run pytest` runs the Python tests alone.

## Rules the tests hold

- Every API operation has an `operation_id`, a one-line docstring and no optional inputs.
- A payment over the limit is refused until a handler signs off, a payment must equal the approved payout, and a claim can be paid once.
- Tests never call a model: the agent tests use stub models, and a stub backend database in a temporary file.
- No code in `backend/` or `agent/` reads the handlers' answer key in `data/`.
