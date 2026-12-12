# Plan: the harness

Builds `docs/HARNESS.md` on the pilot in `docs/STATUS.md`, with the stack in `docs/TECH_STACK.md`. Six phases, each building on the last. Every criterion is a checkbox I verify myself; browser checks use the Playwright MCP server. `docs/PLAN.md` stays as it is.

| The brief asks for | Phase |
|---|---|
| 5. Failures put right: a second failure leaves a claim for a handler, no double decide or pay | 1 |
| 2. The to-do list, stored for the dashboard | 1 |
| 7. Instructions for the queue and for a claim | 2 |
| 4. The manual and the wording looked up by section | 2, 3 |
| 6. The default model; 3. A fresh helper for each claim | 3 |
| 1. One run works the queue, with a cap; 2. The to-do list; 5. The check for missed claims | 4 |
| What the dashboard shows | 5 |
| Docs, end to end tests, a live run | 6 |

## Decisions to review

- **Two agents, built on `create_agent`.** A queue agent runs the queue. Its `work_claim` tool starts a new claim agent for one claim, with a clean context, and returns one line. We use LangChain's own middleware (model and tool retries) and no other agent framework, as the brief asks. Deep Agents is in `pyproject.toml` for the course labs and the product does not import it.
- **Our own to-do tool, not LangChain's `TodoListMiddleware`.** Its items have three states and the brief needs a fourth, left for a handler. The queue agent's `write_todos` tool replaces the list, and the list is stored on the run in the backend, so the dashboard reads it from the API like everything else.
- **A fifth claim status, `left_for_handler`.** A claim that fails twice has to leave the queue, or the next run picks it up again. The pilot kept four statuses, so this changes the spec's list, and I update `docs/SPEC.md`. A referral stays a decision and `awaiting_signoff` stays as it is; the three are different things. It uses Raspberry, the alert color. There is no handler action for it yet: the handlers see it in the queue and deal with it by hand.
- **The backend counts failures.** `failed_attempts` is a new column on a claim. The first `fail_claim` returns the claim to `waiting`, as today. The second sets `left_for_handler`. The agent cannot get this wrong, because the rule is not in a prompt.
- **No double decisions.** Today `decide_claim` works again on a claim that is approved but not yet paid. It will return 409 once a decision exists. Payment is already refused for a claim that is paid.
- **Runs.** A new `runs` table holds a run's cap, to-do list, summary and times. The dashboard shows the latest run. A run with no `--cap` gets a cap equal to the number of waiting claims, so the cap is always a number. A retry of a claim already worked in the run does not use up the cap.
- **A gate on finishing.** The queue agent ends by calling `finish_run`. The tool refuses while a waiting claim is still within the cap, naming it. If the agent ends without calling it, or the run fails, the runner closes the run with a note saying so, so a run never stays open and the dashboard never shows one running for ever.
- **A named claim skips the queue agent.** `uv run -m agent CLM-1001` runs one claim agent, the same code `work_claim` uses, with no run and no to-do list.
- **Claims are worked one at a time.** The `work_claim` description says so. The backend already refuses to start a claim that is not waiting, so two calls on one claim cannot both run.
- **Lookup tools.** The claim agent loses `get_policy_wording` and gets `list_sections`, `search_documents` and `read_section`, all backend operations over the wording and the manual. Search is keyword scoring on section titles and text, with no new dependency. The contents list is the fallback when a search misses. The backend keeps `get_policy_wording`.
- **What the claim page shows it read.** The dashboard builds the list from the claim's `read_section` steps, so the backend stores nothing new for it.
- **Instructions are goals and rules.** There are two files, `backend/instructions/queue.md` and `backend/instructions/claim.md`, written from the wording and the manual and not as a step-by-step script, so the agent can cope with harder claims. They replace `backend/instructions.md`, and `get_instructions` becomes `get_queue_instructions` and `get_claim_instructions`.
- **Retries.** Both agents get `ModelRetryMiddleware` with `on_failure="error"`, so a failure that survives the retries raises and the claim's failure message shows the real error. The claim agent's backend tools get `ToolRetryMiddleware`. A retried `decide_claim` or `pay_claim` after a timeout is safe because the backend refuses to do either twice. The retry delays are constants the tests set to 0.
- **Step limit.** The claim agent's limit goes from 40 to 60 graph steps, because looking things up takes more turns. The queue agent's limit grows with its cap.
- **Reseeding.** The brief says to reseed before a live run, and nothing does that today. I add `uv run -m backend.seed`, which empties the database and seeds it again. Your existing `backend/undercover.db` has the old table definitions, so run it once after Phase 1.
- **Left out.** Killing the agent process with a hard kill can still leave one claim in progress. A normal error cannot. A sweep for that is not in the brief. Scoring against `data/evals/` stays out, and I do not open that folder.

## Backend API changes

Every operation has an `operation_id`, a one-line docstring and no optional inputs.

| operation_id | Route | Purpose |
|---|---|---|
| `start_run` | `POST /api/runs` | Start a run with its cap |
| `get_current_run` | `GET /api/runs/current` | The latest run, or null |
| `update_todos` | `PUT /api/runs/{run_id}/todos` | Replace the run's to-do list |
| `finish_run` | `POST /api/runs/{run_id}/finish` | Record the summary and close the run |
| `get_queue_instructions` | `GET /api/instructions/queue` | The queue agent's instructions, as text |
| `get_claim_instructions` | `GET /api/instructions/claim` | The claim agent's instructions, as text |
| `list_sections` | `GET /api/documents/{document}/sections` | The contents of the wording or the manual |
| `search_documents` | `GET /api/documents/search` | Sections of either document that match a query |
| `read_section` | `GET /api/documents/{document}/sections/{section}` | One section in full |

`get_instructions` goes. `fail_claim`, `decide_claim` and `list_claims` change as Phase 1 says. A to-do item is a task and one of `todo`, `in_progress`, `done` or `left_for_handler`.

## Phase 1: Backend: failures, double decisions and runs

Builds the rules that keep a long run safe, and the run record the to-do list is stored on. Moves the schema to five statuses and adds `failed_attempts` to claims. Adds `uv run -m backend.seed`.

- [x] `uv run pytest` passes with coverage of at least 80%; coverage counts `agent/` as well, so it is measured on the whole suite and not on `backend` alone
- [x] `fail_claim` the first time sets `waiting`, `failed_attempts` 1 and the message; `start_claim` clears the message and keeps the count (tested)
- [x] `fail_claim` the second time sets `left_for_handler`, `failed_attempts` 2, and keeps the message and the steps; `start_claim` on it returns 409; `list_claims` and `get_claim` return the status and the count (tested)
- [x] `decide_claim` on a claim that already has a decision returns 409 and the first decision is unchanged, for an unpaid approval, a decline and a refer (tested)
- [x] `pay_claim` twice still returns 409 on the second call and the amount paid does not change (existing test kept)
- [x] `start_run` with a cap of 5 returns a run with an empty to-do list and no finish time; a cap of 0, a missing cap or a text cap returns 422
- [x] `get_current_run` returns null before any run, and the latest run once there are two (tested)
- [x] `update_todos` stores the list in order and replaces the earlier one; a status outside the four returns 422; an unknown run returns 404
- [x] `finish_run` stores the summary and the time; a second `finish_run` returns 409
- [x] After a claim is worked, a run is started and `uv run -m backend.seed` runs on a temporary database, the database holds 25 waiting claims, no steps and no runs (tested)
- [x] The OpenAPI test shows every operation has an `operation_id`, a docstring and no optional inputs
- [x] The test that no backend code opens `data/evals/` still passes

## Phase 2: Backend: instructions and documents

Builds the two instruction files, the lookup operations over the wording and the manual, and replaces `get_instructions`. The instructions are written from `data/policy_wording.md` and `data/claims_manual.md` and set out the goal, the rules and what a good reason looks like, not a numbered script. The queue instructions cover choosing an order, keeping the to-do list, retrying a failed claim after the others, and ending with a short summary for the handlers that names any claim left for a handler. The claim instructions cover the order of authority (the wording first, the manual for what it leaves open), looking up what the claim needs rather than expecting it in the prompt, the three decisions, the payout, the $1,000 rule and the two or three sentence reason.

- [x] `get_queue_instructions` and `get_claim_instructions` return the text of their files; the old `get_instructions` route is gone (tested)
- [x] Neither instruction file refers to `data/evals/` or to an answer key, and no new backend code opens that folder (tested); I did not open `data/evals/` to write them
- [x] `list_sections` returns 14 sections for the manual and 12 for the wording, each with a number and a title; an unknown document returns 404
- [x] `read_section` for the manual's section 9 returns its heading and the text about a third claim in 12 months; for the wording's section 10 it returns "How we work out your payment"; an unknown section returns 404
- [x] `search_documents` puts the manual's section 7 in the top three for "wild animals", section 10 for "meals without receipts" and section 9 for "third claim in 12 months", and returns each hit's document, number, title and a short excerpt (tested)
- [x] A query that matches nothing returns an empty list, not an error
- [x] The OpenAPI test passes for every new operation
- [x] `uv run pytest` passes with coverage of at least 80%, measured on the whole suite

## Phase 3: The claim agent

Rebuilds the pilot's agent as a claim agent that can be started fresh for one claim, in modules for the backend client, the model, the claim agent and the CLI, so the queue agent can use it in Phase 4. It uses the new lookup tools and the claim instructions, the retry middleware, and `deepseek/deepseek-v4.1-flash` at low reasoning effort as the default model, with `MODEL_NAME` still overriding it. `run(claim_id, thread_id)` keeps recording every tool call as a step on the claim and still returns a one-line result. It never raises for a claim it could not start. The pilot's tests move with it.

- [x] `uv run pytest agent` passes; tests use a stub model and never call a real one
- [x] The claim agent's tools are exactly `get_claim`, `get_policy`, `get_customer`, `list_sections`, `search_documents`, `read_section`, `decide_claim` and `pay_claim`; none of `sign_off_claim`, `start_claim`, `add_step`, `fail_claim` or `get_policy_wording` is among them (tested)
- [x] With a stub that lists the manual's sections, reads sections 9 and 10, decides and pays $420.00, the claim ends `decided`, and its steps include both `read_section` calls with the document and section as the input and the section's heading as the start of the output
- [x] Every pilot behavior still passes with a stub: an over-limit payment blocked and the run finishing, an over-limit approval left unpaid not being a failure, no decision, an approval within the limit that is never paid, and a model error each leave the claim as before
- [x] A claim that ends unfinished the first time is `waiting` and its result line says it is back in the queue; the second time it is `left_for_handler` and the line says so (tested)
- [x] A stub that calls `decide_claim` twice gets the 409 text the second time, and the claim holds the first decision (tested)
- [x] A claim that is not waiting is not started, no failure is recorded against it, and `run` returns a line saying why (tested)
- [x] A step limit is set on every run; a stub that never stops ends at it with the failure message naming the limit (tested)
- [x] A model that fails once and then answers makes the run succeed with no failure recorded; a model that always fails leaves the claim with the real error text as its failure after the retries (tested, retry delays set to 0)
- [x] A backend call that times out once is retried and the claim's step is recorded once (tested)
- [x] The claim agent loads its instructions from `GET /api/instructions/claim`; no file under `agent/` contains instruction text or reads `data/` (tested)
- [x] `model()` returns `deepseek/deepseek-v4.1-flash` with low reasoning effort by default and the `MODEL_NAME` model when it is set (tested)
- [x] `uv run -m agent CLM-1001` still works one claim (tested with the stub)
- [x] `uv run pytest` passes with coverage of at least 80%

## Phase 4: The queue agent and the command line

Builds the queue agent and `uv run -m agent`. The queue agent has four tools: `list_waiting_claims` (id, type, amount, summary, failed attempts and last failure for each), `write_todos`, `work_claim` and `finish_run`. It chooses the order itself and keeps its own to-do list. `work_claim` checks the cap, starts a claim agent with a fresh context, always catches whatever that agent raises, makes sure the claim is not left in progress, and returns one line from the claim's stored state, not from what the model says. The runner starts the run, streams it with a step limit that grows with the cap, prints each claim's line as it arrives, closes the run if the agent did not, and prints the summary.

- [x] The queue agent's tools are exactly the four above, with none of the claim agent's tools and none of `sign_off_claim`, `start_claim`, `add_step` or `fail_claim` (tested)
- [x] With a stub queue agent and a stub claim agent over three claims, the run is stored with its cap, each `write_todos` call replaces the stored list, the final list holds the statuses the stub wrote, the three claims are decided, and `finished_at` and the summary are stored (tested)
- [x] The claim agent's first model call sees only its instructions and one message naming the claim, on the third claim as on the first, and the queue agent's messages never hold a claim's story or documents (tested)
- [x] With a cap of 2 over five waiting claims, exactly two are worked, `work_claim` on a third returns a cap message and starts nothing, and three claims stay `waiting` (tested)
- [x] A claim whose agent raises does not stop the run: the next claim is worked, the failed claim is `waiting` with its message and `failed_attempts` 1, and the run still finishes (tested)
- [x] A failed claim is tried again in the same run, using no extra cap, and then decided; its steps from both attempts are kept (tested)
- [x] A claim that fails twice is `left_for_handler`, a third `work_claim` on it returns a line saying it was not started and why, and the summary names it (tested)
- [x] `finish_run` called with a waiting claim still within the cap returns an error naming that claim and does not close the run; once it is worked, `finish_run` closes it (tested)
- [x] `finish_run` is accepted when only claims beyond the cap or left for a handler remain (tested)
- [x] A queue agent that ends without `finish_run`, or raises after its retries, leaves no claim `in_progress`, and the runner closes the run with a summary saying how it ended (tested)
- [x] The queue agent loads its instructions from `GET /api/instructions/queue` (tested)
- [x] `uv run -m agent` runs the queue, `uv run -m agent --cap 5` caps it, and `uv run -m agent CLM-1001` works one claim with no run; a claim that is not waiting, `CLM-1001 --cap 2` and `--cap 0` each print a clear error and exit with a non-zero code; with no waiting claims it says so and starts no run (all tested)
- [x] `uv run pytest` passes with coverage of at least 80%

## Phase 5: Dashboard

Builds what the team sees. The queue page gets a run panel above the status tiles with the to-do list, the cap and, once the run is closed, the summary. The claim page gets a panel of the sections the agent read. The instructions page shows both sets. The brand colors are as in `docs/BRAND.md`: the four to-do states reuse the status colors (to do Cerulean, in progress Coral, done Sea Green, left for a handler Raspberry), with no one-sided borders and no gradients.

- [x] `npm run check:ts` passes with 80% coverage, with vitest tests that stub `fetch`
- [x] The status type, tiles, chips and filter include `left_for_handler`, labeled "Left for a handler"; a waiting claim that has failed once shows "Failed once, back in the queue" with its message, and a claim left for a handler shows its message (tested)
- [x] The run panel shows the to-do items with a chip for each state, the cap, "Running" or "Finished", and the summary once the run is closed; with no run it says there is no run yet (tested)
- [x] The run panel keeps refreshing every two seconds and shows a changed list without a reload (tested with a stubbed `fetch`)
- [x] The claim page lists the sections the agent read, from its `read_section` steps, such as "Claims manual, 9. Repeat claims", and the steps panel gives the new tools plain labels (tested)
- [x] The instructions page shows both sets, each under its own heading ("UnderCover Agent: running the queue" and "UnderCover Agent: working a claim"), read only, with no edit control (tested)
- [x] Browser check with Playwright MCP: with a stub run in progress, the queue page at http://localhost:5173 shows the to-do list filling in and being ticked off, and the page shows no console errors
- [x] Browser check in light and dark mode: the run panel and the new chips are readable and use the brand colors
- [x] No `any` in the TypeScript and no brand rules broken (checked by reading the styles)

Notes from the build. The Playwright MCP server was not connected in this session, so I ran the browser checks with Playwright itself: a script drove Chromium against a throwaway backend and dashboard in light and dark mode, moved the run on through the API while the page was open, collected console and page errors (none), and saved screenshots that I read. The check showed that a selected status tile never took its status color, which left "Waiting" in white on a pale background in light mode. That was in the pilot. Selected tiles now fill with their status color.

## Phase 6: End to end, docs and a live run

- [x] Playwright tests, with a stub agent driving the API on a temporary database, cover: the to-do list appearing and its items changing on the queue page; a closed run's summary; a claim left for a handler after two failures, with its message; a failed claim going back to waiting and then being decided; the sections read on a claim page; both sets of instructions on a read-only page
- [x] The earlier e2e tests are updated for the new instructions and statuses and still pass
- [x] `docs/SPEC.md` no longer lists the manual under "Not for now". It says decisions follow the wording and then the manual, that a run works the queue and keeps a to-do list the team can see, that a claim that fails twice is left for a handler, and that the team can read both sets of instructions and what the agent read on a claim
- [x] `docs/TECH_STACK.md` names the default model, the two entry points (the queue run and one claim) and the middleware used
- [x] `docs/STATUS.md` describes what is built and every command: `npm run dev`, `uv run -m agent`, `uv run -m agent --cap 5`, `uv run -m agent CLM-1001` and `uv run -m backend.seed`, and says to reseed once because the table definitions changed
- [x] `README` stays short, no emojis
- [ ] `npm run check` passes in full: ruff, pyright, pytest at 80%, ESLint, Prettier, tsc, vitest at 80% and Playwright
- [ ] Live run on the default model: `uv run -m backend.seed`, then `npm run dev`, then `uv run -m agent --cap 5`. Five claims are worked, the other 20 stay `waiting`, and the queue page shows the to-do list filling in and being ticked off, and each claim page shows its steps and the sections it read (checked by hand, once; needs a valid `OPENROUTER_API_KEY`)
- [ ] Every phase is committed with the pre-commit hook passing, with no `--no-verify`

## After the harness

Not part of this plan: scoring the agent against the handlers' decisions in `data/evals/`, an action for handlers to take back a claim left for them, and a sweep for claims left in progress by a killed process. Each waits until you ask.
