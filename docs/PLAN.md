# Plan: the claims pilot

Builds `docs/SPEC.md` on the skeleton in `docs/STATUS.md`, with the stack in `docs/TECH_STACK.md`. Six phases, each building on the last. Every criterion is a checkbox I verify myself; browser checks use the Playwright MCP server.

## Decisions to review

- **The backend owns the agent's instructions.** The agent may reach claims and instructions only through the API, so the instructions live in `backend/instructions.md`. The agent fetches them at the start of each run and the dashboard shows the same text, read only.
- **Statuses.** The data has every claim as `open`. The backend seeds them as `waiting`, then `in_progress`, `awaiting_signoff` or `decided`.
- **Where the $1,000 rule is enforced.** In the backend, in the pay operation, using `payout_approval_limit` from `data/company.json`. An agent that tries to pay an over-limit claim gets a 409, whatever its prompt says.
- **Sign-off.** The spec says a handler signs off but not how. I add one backend operation and a Sign off button in the dashboard that asks which handler is signing, since there is no sign-in. Say if you would rather leave the button out for the pilot.
- **A failed run.** If a run raises, hits its step limit, ends without recording a decision, or ends with an approval at or under the limit that was never paid, the runner records the failure on the claim, which goes back to `waiting` with the failure message and the steps it took kept. The queue and the claim page show the failure. A later run starts the claim again and clears the message. I add no fifth status, so the four in the spec stay as they are.
- **Every decision is explained.** A decision always stores its explanation and the relevant policy section, and the API returns both.
- **Agent steps.** The agent's tool calls and results are recorded by the runner as it streams, so the record does not depend on the model remembering to log.
- **The answer key stays out.** The backend never loads `data/evals/`, and a test checks the seed code does not mention it. I do not open `data/evals/` in this plan. Scoring the agent against it is a later step, when you ask.
- **Claims manual.** Not loaded. The agent works from `data/policy_wording.md` alone.
- **No new dependencies expected.** SQLite through the standard library, FastAPI and LangChain are already in `pyproject.toml`. The dashboard uses plain React state and polling, no router or query library.

## Backend API

Every operation has an `operation_id`, a one-line docstring and no optional inputs. Paying is separate from deciding and takes the amount.

| operation_id | Route | Purpose |
|---|---|---|
| `list_claims` | `GET /api/claims` | The queue with each claim's status |
| `get_claim` | `GET /api/claims/{claim_id}` | One claim in full, with its decision and steps |
| `get_policy` | `GET /api/policies/{policy_id}` | A policy, with its plan's limits |
| `get_customer` | `GET /api/customers/{customer_id}` | A customer with claim history |
| `get_policy_wording` | `GET /api/policy-wording` | The wording, as text |
| `get_instructions` | `GET /api/instructions` | The agent's instructions, as text |
| `list_handlers` | `GET /api/handlers` | The three handlers |
| `start_claim` | `POST /api/claims/{claim_id}/start` | waiting to in progress |
| `add_step` | `POST /api/claims/{claim_id}/steps` | Record a step the agent took |
| `decide_claim` | `POST /api/claims/{claim_id}/decision` | Record approve, decline or refer, payout, reason and policy section |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | Pay the amount; blocked above the limit until sign-off |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | A handler signs off an over-limit payout |
| `fail_claim` | `POST /api/claims/{claim_id}/failure` | Record why a run failed and return the claim to waiting |

## Phase 1: Data and read API

Builds the SQLite store, seeded from `data/` on startup, and the read operations. Seeding is idempotent: it never overwrites existing rows, so a restart keeps the agent's work. The database file goes in a git-ignored path.

- [x] `uv run pytest backend` passes, with tests for seeding and each read route
- [x] `GET /api/claims` returns 25 claims, all `waiting`, in claim id order
- [x] `GET /api/claims/CLM-1001` returns the story, items, documents, and empty decision and steps
- [x] `GET /api/policies/POL-2001` returns the plan and its limits; `GET /api/customers/CUS-3001` returns the claim history
- [x] `GET /api/policy-wording` returns the text of `data/policy_wording.md`
- [x] An unknown claim id returns 404
- [x] Restarting the backend does not reset a claim's status (tested)
- [x] The OpenAPI schema shows every operation has an `operation_id` and a docstring summary (tested)
- [x] A test fails if any backend code opens `data/evals/`, and `grep -ri evals backend agent` finds no code that reads it

## Phase 2: Decisions, payment and sign-off

Builds the write operations and the claim state machine: `waiting` → `in_progress` → `decided`, or → `awaiting_signoff` → `decided` for an approved payout over $1,000.

- [x] `start_claim` moves a waiting claim to `in_progress`; starting it again returns 409
- [x] `decide_claim` with decline or refer sets the claim to `decided`, payout 0, and stores the reason and policy section
- [x] For approve, decline and refer alike, `get_claim` returns the decision's explanation and policy section exactly as stored (one test per decision)
- [x] `decide_claim` with approve for $420.00 keeps the claim `in_progress` until `pay_claim` is called with $420.00
- [x] `pay_claim` with an amount that differs from the approved payout returns 409
- [x] `pay_claim` on a claim that is already paid returns 409 and the amount paid does not change; the same for a declined claim and a referred claim, and for a claim that has no decision yet (one test each)
- [x] `fail_claim` on an `in_progress` claim sets it to `waiting`, stores the failure message, and keeps its steps; `get_claim` and `list_claims` return the message; `start_claim` clears it; `fail_claim` on a claim in any other status returns 409
- [x] `decide_claim` with approve for $1,250.00 sets the claim to `awaiting_signoff`
- [x] `pay_claim` on that claim returns 409 and nothing is recorded as paid, whatever the amount (tested at $1,250.00 and at $1.00)
- [x] `sign_off_claim` with a handler id from `handlers.json` releases the payment, records the handler's id and name and the time of sign-off, returns them from `get_claim`, and sets the claim `decided`; an unknown handler returns 404; signing a claim that is not awaiting sign-off returns 409
- [x] Decline and refer need a reason and a policy section; an approve needs a payout above 0 (invalid bodies return 422)
- [x] `add_step` appends a step with a timestamp, and `get_claim` returns the steps in order
- [x] `uv run pytest backend` passes with coverage of at least 80%

## Phase 3: The agent

Builds the UnderCover Agent in `agent/`. The instructions are written into `backend/instructions.md`: how to decide from the wording, how to calculate the payout (section 10 of the wording), what makes a refer, and to explain the decision in two or three sentences with the relevant section. The agent has exactly six tools, all calling the backend: get claim, get policy, get customer, get policy wording, decide and pay. It never gets `sign_off_claim`, `start_claim`, `add_step` or `fail_claim`; the runner alone starts the claim, records steps and records failures, and only a handler signs off. The runner records each tool call and result as a step.

- [x] `uv run pytest agent` passes; tests use a stub model and never call a real one
- [x] With a stub model that approves $420.00, the run starts the claim, records steps, decides, pays and leaves the claim `decided` in a test backend
- [x] With a stub model that approves $1,250.00 and then tries to pay, the pay call fails with 409, the claim ends `awaiting_signoff` and the agent run finishes without raising
- [x] A step limit is set on every run. With a stub model that never stops calling tools, the run ends at the limit, and the claim is `waiting` with a failure message that names the limit and the steps kept (tested)
- [x] With a stub model that raises an error, the claim leaves `in_progress`, shows the error as its failure, and the CLI carries on to the next claim and prints the failure (tested)
- [x] With a stub model that ends without recording a decision, the claim is returned to `waiting` with a failure message (tested)
- [x] With a stub model that approves $420.00 and ends without paying, the claim is returned to `waiting` with a failure message saying the approved payment was not made (tested)
- [x] With a stub model that approves $1,250.00 and ends without trying to pay, the claim is `awaiting_signoff` and not a failure (tested)
- [x] A test checks the agent's tool list is exactly the six names for get claim, policy, customer and wording, decide and pay, and that none of `sign_off_claim`, `start_claim`, `add_step` or `fail_claim` is among them
- [x] The agent loads its instructions from `GET /api/instructions`; no file under `agent/` contains the instructions text or reads `data/`
- [x] `uv run -m agent CLM-1001` works one claim, and `uv run -m agent` works every waiting claim in claim id order, skipping claims that are not waiting (both tested with the stub; both documented in `docs/STATUS.md`)
- [x] The thread id for each run is unique, and the CLI prints a one-line result per claim
- [ ] A real run on `CLM-1001` with `MODEL_NAME=openrouter/free` or the default model ends with a decision, reason and policy section stored on the claim (checked by hand, once; needs `OPENROUTER_API_KEY`)
  - Not done yet: OpenRouter rejects the key in `.env` (`401 User not found`; the value is about 11 characters, so it looks like a placeholder). The run did show a model failure recorded on the claim, which went back to `waiting`. Put a valid `OPENROUTER_API_KEY` in `.env`, then run `uv run -m agent CLM-1001` with the backend up.
- [x] `uv run pytest` passes with coverage of at least 80%

## Phase 4: Dashboard queue and claim detail

Builds the dashboard in React and TypeScript with strict types and a typed API client. The layout follows `docs/BRAND.md`: Instrument Sans, JetBrains Mono for ids and amounts, Sea Green, Marigold and Coral for the states, light and dark through `prefers-color-scheme`, rounded panels with no outline and no one-sided borders. Money is shown as $1,250.00.

- [x] `npm run check:ts` passes with 80% coverage, with vitest tests that stub `fetch`
- [x] The queue page lists all 25 claims with id, customer, claim type, amount claimed and a status chip; a count per status is shown above the list
- [x] A claim with a failure shows it in the queue and on its page, in the alert color, with the message
- [x] The queue filters by status
- [x] Selecting a claim opens its page with the story, items, documents, policy summary, customer history and, once decided, the decision, payout, reason and policy section
- [x] Browser check with Playwright MCP: the queue loads at http://localhost:5173, a claim opens, and the page shows no console errors
- [x] Browser check in light and dark mode: text is readable and the colors match the brand
- [x] No `any` in the TypeScript and no brand rules broken (checked by reading the styles)

## Phase 5: Live steps, instructions and sign-off

Adds what the team needs to see while the agent works, and the sign-off action.

- [x] While a claim is `in_progress`, its page polls and shows each step as it arrives, with time and what the agent did; polling stops when the claim is `decided`
- [x] An Instructions page shows the agent's instructions, read only, with no edit control
- [x] A claim in `awaiting_signoff` shows the amount, a handler picker and a Sign off button; signing off updates the page to `decided` with the name of the handler who signed and when
- [x] The Sign off button is not shown for any other status
- [x] Browser check with Playwright MCP: run `uv run -m agent CLM-1001` with the stub or a real model while watching its page, and see the steps appear and the status change
- [x] vitest tests cover polling, the instructions page and sign-off; `npm run check:ts` passes

## Phase 6: End to end and handover

- [x] Playwright tests, with the backend running on a temporary database and a stub agent run through the API, cover: the queue lists claims; a claim's steps and decision appear; an over-limit claim shows awaiting sign-off, the payment is blocked, and signing off completes it with the handler and time shown; a failed run shows its failure on the claim; the instructions page is read only
- [x] The existing health e2e test is kept or replaced by the queue test, and still passes
- [x] `docs/STATUS.md` describes what is built, how to run the backend, dashboard and agent (`npm run dev`, `uv run -m agent`, `uv run -m agent CLM-1001`) and the tests
- [x] `README` stays short, no emojis
- [ ] `npm run check` passes in full: ruff, pyright, pytest at 80%, ESLint, Prettier, tsc, vitest at 80% and Playwright
- [ ] Every phase is committed with the pre-commit hook passing, with no `--no-verify`

## After the pilot

Not part of this plan: scoring the agent against the handlers' decisions in `data/evals/`, and the claims manual. Both wait until you ask.

## Decisions made while building

Choices the plan left open, recorded here so you can review them.

- **Sign-off pays.** `sign_off_claim` records the sign-off and the payment of the approved payout in one step, and the claim becomes `decided`. After that `pay_claim` returns 409 because the claim is already paid. `pay_claim` on any payout over the limit is always blocked.
- **A failed run drops an unpaid approval.** `fail_claim` clears the decision as well as setting the claim to `waiting`, so a waiting claim never shows a decision. The failure message says what happened and the steps stay.
- **Decline and refer carry a payout of 0.** A decline or refer with a payout above 0 is a 422, as is an approve with 0.
- **Amounts are rounded to cents** on the way in, so the check that a payment matches the payout compares whole cents.
- **Steps can be added in any status.** The runner records a tool's step after the tool returns, which can be after the claim has changed status.
- **Customers.** `get_customer` returns the name, customer since date and claim history only. Contact details and date of birth stay in the database and are not served.
- **Browser checks.** The Playwright MCP server was not connected in this session, so I ran the browser checks with Playwright itself: a script drove Chromium against the running app in light and dark mode, counted rows and tiles, followed links, collected console and page errors, and saved screenshots that I read. The same tool runs the end-to-end tests in Phase 6.
- **Dashboard.** The route is the URL hash (`#/`, `#/claims/CLM-1001`, `#/instructions`), with no router library. Each status has one color: waiting Cerulean, in progress Coral, awaiting sign-off Marigold, decided Sea Green. A failed run uses Raspberry. The status counts above the queue are also the filter buttons. The queue refreshes every two seconds, and a claim page refreshes every two seconds until it is decided, plus once more after that to catch the agent's last step.
- **Live view.** A claim page refreshes every two seconds while it is waiting, in progress or awaiting sign-off, so a page opened before the agent starts notices the run, and the agent's blocked pay attempt shows up. The agent's tool calls appear as steps with the time, what it did in plain words, and the raw call and result under Details. A refused call, such as a blocked payment, carries a Refused chip. The live browser check ran the real runner (`agent.main.run`) with a scripted stub model that pauses between turns, because no working model key was available.
- **Sign-off in the dashboard.** The panel asks which handler is signing off, since there is no sign-in. Signing off pays the claim, as in the backend.
