# Status

The claims pilot in `docs/PLAN.md` is built: the backend, the UnderCover Agent and the dashboard, with every check in place. One thing is not done yet: the agent has not run against a real model, because the OpenRouter key in `.env` is rejected (see the end).

## What is built

### Backend

`backend/` is FastAPI and SQLite. On startup it creates the tables and seeds them from `data/`. Seeding never overwrites a row, so a restart keeps a claim's status. All 25 claims start as `waiting`. The database is `backend/undercover.db`, git-ignored; set `DATABASE_PATH` to use another file. Interactive API docs are at http://localhost:8000/docs.

Every operation has an `operation_id`, a one-line docstring and no optional inputs.

| Operation | What it does |
|---|---|
| `list_claims`, `get_claim` | The queue, and one claim in full with its decision, payment, sign-off and steps |
| `get_policy`, `get_customer` | A policy with its plan's limits, and a customer's name and claim history. Contact details and date of birth are not served |
| `get_policy_wording` | The whole wording, as text |
| `get_queue_instructions`, `get_claim_instructions` | The two sets of instructions, as text (`backend/instructions/queue.md` and `claim.md`) |
| `list_sections`, `search_documents`, `read_section` | The contents of the wording or the claims manual, a keyword search across both, and one section in full |
| `list_handlers` | The three handlers |
| `start_claim`, `add_step`, `fail_claim` | The runner's operations: start a claim, record a step, record a failed run |
| `decide_claim`, `pay_claim` | Record approve, decline or refer; pay the approved payout |
| `sign_off_claim` | A handler signs off an over-limit payout, which pays it |
| `start_run`, `get_current_run`, `update_todos`, `finish_run` | A run of the agent: its cap, its to-do list and its summary. `get_current_run` returns the latest run, or null |

A claim moves `waiting`, `in_progress`, then `decided`. A claim never gets a second decision. An approval over the $1,000 limit (`payout_approval_limit` in `data/company.json`) moves to `awaiting_signoff`, and `pay_claim` is refused for it whatever the amount, until `sign_off_claim` by one of the handlers pays it. A payment must equal the approved payout and a claim is paid once. A failed run goes back to `waiting` with its failure message and its steps kept, and an unpaid approval is dropped; `start_claim` clears the message. `failed_attempts` counts failed runs, and the second one sets `left_for_handler`, a claim the agent does not pick up again.

### Agent

`agent/` is LangChain `create_agent` on OpenRouter, with `deepseek/deepseek-v4.1-flash` at low reasoning effort or the model in `MODEL_NAME`. It is in five modules: `api.py` (the backend client), `model.py` (the model and its retries), `claim.py` (the claim agent), `queue_agent.py` (the queue agent) and `__main__.py` (the command line).

**The queue agent** runs the queue. It has four tools: `list_waiting_claims`, `write_todos`, `work_claim` and `finish_run`. It reads its instructions from `get_queue_instructions`, chooses the order itself and keeps a to-do list, which `write_todos` stores on the run for the dashboard. A run has a cap, the most claims it may work. `work_claim` refuses past the cap, and a claim worked again after a failure does not use the cap up. `finish_run` refuses while a waiting claim is still within the cap and names the claims missed. If the agent ends without finishing, or fails, the runner closes the run with a note on why. A step limit grows with the cap.

**The claim agent** works one claim from a clean start, so each `work_claim` begins with only the claim agent's instructions and the claim's id. `claim.run(claim_id, thread_id)` loads the instructions from `get_claim_instructions`, starts the claim, lets the model work it with eight tools and records each tool call and result as a step on the claim. The tools are `get_claim`, `get_policy`, `get_customer`, `list_sections`, `search_documents`, `read_section`, `decide_claim` and `pay_claim`. The agent looks up the sections of the wording and the manual it needs and is handed neither document. The model cannot start a claim, sign off, or record steps and failures. `work_claim` returns one line from the claim's stored state, such as `CLM-1003: approve $420.00, decided`.

A model call that fails is retried twice, and a backend call that raises is retried twice, then goes back to the model as text. A model call that still fails raises, so the claim shows the real error. A claim run is limited to 60 graph steps. If a claim run raises, hits the limit, ends with no decision, or approves a payout within the limit without paying it, the claim goes back to `waiting` with the reason, and the second time it is `left_for_handler`. An over-limit approval that is left unpaid is correct, not a failure. Tool errors, such as a refused payment, go back to the model as text. One bad claim never stops the run and no claim is left in progress.

### Dashboard

`dashboard/` is React, Vite and strict TypeScript with a typed API client (`src/api.ts`), styled to `docs/BRAND.md` in light and dark mode.

- `#/` the queue. At the top is the run panel: the latest run's to-do list, with a chip for each item (To do, In progress, Done or Left for a handler), its cap, how many items are done and, once the run is closed, the summary for the handlers. It refreshes every two seconds, so the list fills in and is ticked off while the agent works. Below it is every claim with customer, type, amount and status. The count per status above the list filters it. A claim that failed shows in the alert color how often and where it went, such as "Failed once, back in the queue" or "Failed twice, left for a handler", with the message. A selected status tile fills with its status color.
- `#/claims/CLM-1001` a claim: story, items, documents, policy, customer history and, once decided, the decision, payout, reason and policy section. "What the agent read" lists each section of the wording and the manual the agent read. While the claim is waiting, in progress or awaiting sign-off the page refreshes every two seconds and lists each step the agent took; refreshing stops once it is decided. A claim awaiting sign-off has a handler picker and a Sign off button.
- `#/instructions` both sets of the agent's instructions, for running the queue and for working a claim, read only.

## Run

- `uv sync` and `npm install` once.
- `npm run dev` starts the backend on http://localhost:8000 and the dashboard on http://localhost:5173.
- `uv run -m backend.seed` empties the database and seeds it again, with every claim waiting. Run it once after pulling this build, because the table definitions changed.
- With the backend running, `uv run -m agent` runs the queue agent on every waiting claim, prints one line per claim as it is worked and then the summary. `uv run -m agent --cap 5` works at most five claims and leaves the rest waiting, which is the way to try it. `uv run -m agent CLM-1001` works one claim, which must be waiting, with no run and no to-do list. All need `OPENROUTER_API_KEY` in `.env`. Reseed with `uv run -m backend.seed` before a trial.

## Checks

`npm run check` runs everything: ruff, pyright and pytest (80% coverage) for Python; Prettier, ESLint, tsc and vitest (80% coverage) for TypeScript; and the Playwright tests. `uv run pytest` and `npm run check:ts` run the Python and TypeScript tests alone.

- Python tests never call a model: the agent tests use stub models, and every test gets its own temporary database.
- `e2e/` runs its own backend (port 8001, a fresh temporary database) and dashboard (port 5174), apart from `npm run dev`. A stub agent and a stub run drive the backend through the API: the queue, a claim's steps and decision, steps appearing live, an over-limit claim blocked until sign-off, a failed run, the to-do list filling in and being ticked off and the closed run's summary, a claim that fails twice and is left for a handler, a failed claim going back to waiting and then being decided, the sections the agent read, and the read-only instructions page with both sets.
- Rules the tests hold: no code in `backend/` or `agent/` reads the handlers' answer key in `data/`; the claim agent has exactly eight tools and the queue agent exactly four; the agent code holds no instructions and reads no files in `data/`.

## Not done yet

- The agent has not finished a run on a real model. OpenRouter now accepts the key in `.env`, and a live run with `--cap 5` started and wrote its to-do list, but the machine ran out of memory and the run was stopped during its first claim, so a full run has not been checked. To try it: `uv run -m backend.seed`, `npm run dev`, then `uv run -m agent --cap 5` in a second terminal.
- A run stopped from outside, such as a killed process, leaves its run open and its claim in progress. Reseeding clears both. A sweep for them is outside this build.
- Scoring the agent against the handlers' decisions, and the claims manual, are outside the pilot.
