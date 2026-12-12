# Plan: approvals that wait, and work that survives a restart

This plan builds what `docs/DURABLE.md` asks for on top of the harness, in six phases. Each phase leaves `npm run check` green and is committed before the next one starts.

SIDENOTE: For consistency with the course, please read `labs/week2day3.ipynb` and build the solution in the same style as the lab. Where the lab and this brief differ, follow the brief.

When it's done, the claim agent is a LangGraph graph we write ourselves: state, nodes and edges, in the lab's style. Its progress is saved in Supabase after every step. An approval over the limit pauses the graph with `interrupt()`. A handler's sign-off on the dashboard reaches the agent's own small service, which picks the claim up and pays it. A claim stopped partway, by a crash or Ctrl-C, carries on from its last step the next time the agent runs. The backend moves from SQLite to Supabase through SQLAlchemy Core, applies UnderCover's payout rules itself, and treats a repeated decision or payment as done. Every claim the agent works is traced in Langfuse, with one session per claim and thread.

## Before we start: what the student needs to do

- **Langfuse keys.** `.env` has no `LANGFUSE_SECRET_KEY`, `LANGFUSE_PUBLIC_KEY` or `LANGFUSE_BASE_URL`. Please add them, from the Week 2 Day 1 lab, before Phase 1's live checks.
- **The default model.** `MODEL_NAME` is set in `.env`. The brief asks for the live runs on the default model, `deepseek/deepseek-v4.1-flash`, so for those runs I'll clear `MODEL_NAME` in that command's environment, which needs OpenRouter credit. If you'd rather use the free model, say so and I'll note it in `docs/STATUS.md`.
- **Supabase.** The project is reachable through the MCP server. It has no `undercover` schema yet, and the build creates it.

## Design

### Where the lab and the brief differ

The graph follows the lab: a `TypedDict` state with `add_messages`, plain functions as nodes, conditional edges, a `wait_for_sign_off` node that calls `interrupt()`, a `pay` node of its own, `PostgresSaver` and `durability="sync"`. The brief changes four things, and the brief wins:

| The lab | This build, following the brief |
| --- | --- |
| The graph checks `payout > APPROVAL_LIMIT` | The graph never applies the limit. It goes to `wait_for_sign_off` when the backend says the claim is `waiting_for_sign_off` |
| A `decide` node with structured output | The agent keeps its `record_decision` tool, so the backend records and checks every decision as it does today |
| Thread id = claim id | Thread id = a new id for each attempt, as today. A claim that fails with an error starts afresh on a new thread |
| `ON CONFLICT DO NOTHING` in a payments table | The backend treats a repeated decision or payment as done, and the graph calls the backend |

### Modules

The agent keeps the three parts of `docs/CODE_STANDARDS.md` and gains the fourth that the brief names:

| Module | What it is for | Changes |
| --- | --- | --- |
| `agent/api.py` | The backend's API, one function per operation | Gains `work_out_payout`. `pay_claim` now returns the claim |
| `agent/tools.py` | Every tool and the contexts the tools read | Gains `work_out_payout` and loses `pay_claim`. `record_decision` returns a `Command` that puts the claim's status and payout into the graph's state. `work_claim` reads the claims the run has started from the queue agent's state, not from the context |
| `agent/harness.py` | Builds and runs the agents | The claim graph (`ClaimState`, its nodes and edges) replaces `create_agent` and its middleware. The checkpointer, tracing, `work_claim`, `carry_on` and `run_queue` live here |
| `agent/service.py` | **New.** The agent's web service and entry point: `POST /claims/{claim_id}/resume` | Builds the claim graph once at startup and picks up a signed-off claim in the background |
| `agent/__main__.py` | The command line | Carries on with stopped and signed-off claims first. Flushes Langfuse before it exits |
| `backend/database.py` | The tables, as SQLAlchemy Core `Table`s, and the engine | SQLite or Supabase, chosen by `DATABASE_URL` |
| `backend/payout.py` | **New.** UnderCover's payout rules, from `labs/week2day1_payout.py` | The approval limit comes in as an argument, from `settings`, which is seeded from `data/company.json` |
| `backend/agent_service.py` | **New.** The agent service's API for the backend, one function: `resume_claim` | The base URL is `UNDERCOVER_AGENT` or `http://127.0.0.1:8002`, written once, here |
| `backend/main.py` | The operations | Its queries become SQLAlchemy Core. New `work_out_payout`. Sign-off, decision and payment change as shown below |

Dependencies point one way, as today: `__main__` and `service` use `harness`; `harness` uses `tools` and `api`; `tools` uses `api`. In the backend, `main` uses `database`, `documents`, `payout`, `models` and `agent_service`, and none of them uses `main`. The agent never imports the backend, and the backend never imports the agent. Each reaches the other only over HTTP, through its one client module.

### The claim graph

```
START → agent ⇄ tools
                  ├─ no decision yet ─────────────────→ agent
                  ├─ declined or referred ────────────→ END
                  ├─ approved, in progress ───────────→ pay → END
                  └─ approved, waiting for sign-off ──→ wait_for_sign_off → pay → END
agent ── no tool calls ──→ END   (no decision: the harness records the failure)
```

- **State** (`ClaimState`): `messages` (with `add_messages`), `claim_id`, `status` and `payout` (set by `record_decision` from the backend's answer), `signed_off_by`, and `model_calls`.
- **`agent`**: calls the model with the claim instructions and the conversation, and adds one to `model_calls`. Past 30 calls it raises, so the claim fails with an error. Because the count is in the state, it survives a restart. It records the reply and each tool call as steps, as the middleware does today.
- **`tools`**: LangGraph's `ToolNode` with `handle_tool_errors` set to the `refusal` function, so the backend's refusals go back to the model and any other error stops the claim. The node records each tool result, plus the reading step a tool returns as its artifact.
- **`after_tools`**: routes on the `status` that `record_decision` put in the state. The backend decides the status, so the graph never compares a payout with the limit.
- **`wait_for_sign_off`**: calls `interrupt()` with the claim id and the payout. On resume, `interrupt()` returns the handler's name, and the node records a step "Signed off by Dana Whitfield". The step comes after `interrupt()`, so it isn't recorded twice when the node runs again from the top, as the lab showed.
- **`pay`**: calls `pay_claim` with the payout and records it as a tool call and a tool result, so the dashboard shows the payment among the steps.
- The graph is compiled with the checkpointer, and every `invoke` uses `durability="sync"`.
- Recording a decision ends the claim agent's work, so it makes no model call after the decision. The report line is built from the backend's record, as today.

### Claim states and repeats

| Event | Before | After |
| --- | --- | --- |
| Decline or refer recorded | `in_progress` | `decided` |
| Approval within the limit recorded | `in_progress` | stays `in_progress` until it's paid |
| Approval over the limit recorded | `in_progress` | `waiting_for_sign_off` |
| Handler signs off | `waiting_for_sign_off` | `in_progress`, with the sign-off recorded and nothing paid |
| Paid | `in_progress` | `decided` |

An approval stays in progress until it's paid. That way a claim stopped between its decision and its payment is still in progress, and the next run finds it and carries on to the payment. "Decided" now always means the work is finished.

- `record_decision` repeated with the same decision and payout on a claim that already has a decision returns the claim, unchanged. A different decision returns 409.
- `pay_claim` repeated for a claim already paid that amount returns the claim. A different amount returns 409. A held payout with no sign-off still returns 403, whatever the agent does.
- `fail_claim` on a claim that has a decision returns 409. A claim with a decision is never put back in the queue. It carries on to its payment instead.

### Stopped, failed and signed off

- **Stopped** (Ctrl-C, a crash or a restart): the claim is still `in_progress` with a checkpoint. The next run carries on from the checkpoint with `invoke(None, ...)`, on the same thread, with no new attempt.
- **Failed with an error** (`Exception` in `work_claim`): if the claim has no decision, `fail_claim` puts it back in the queue as today, and a later attempt starts afresh on a new thread. If it has a decision, it stays in progress for the next run to finish the payment. Ctrl-C raises `KeyboardInterrupt`, which isn't an `Exception`, so a stopped claim is never failed by mistake.
- **Signed off**: the claim is `in_progress` and its checkpoint has a pending interrupt. Carrying on resumes it with `Command(resume=<the handler's name>)`.
- `carry_on(claim_id)` is the one function for all three. It reads the thread's state with `get_state` and resumes with the handler's name if there's a pending interrupt, or with `None` if there's a next node. A claim in progress with no checkpoint to carry on from goes back in the queue, as `recover()` does today.
- `run_queue` and `uv run -m agent CLM-1001` first call `carry_on` for every claim in progress, then do their own work. This replaces `recover()`.
- **A stopped queue run is finished by the next run.** The queue agent stays on `create_agent`, but its checkpointer moves from `InMemorySaver` to the same `PostgresSaver`, with the run id as its thread id. The claims it has started move from `RunContext` into the queue agent's state (`started`, a list with a reducer), so they're saved with it. When the latest run is still `running`, `run_queue` carries on with that run's thread and its cap instead of starting a new run, and prints that it's doing so. If the run stopped while a claim was being worked, that claim was already carried on, so `work_claim` returns its report without starting it again.

### The agent's service

- `agent/service.py` is a FastAPI app with `health` and `resume_claim` (`POST /claims/{claim_id}/resume`, `202 Accepted`). It follows the API rules too: `operation_id`, a one-line docstring and no optional inputs.
- It builds the claim graph and the checkpointer once at startup and runs each resume as a FastAPI background task. Resumes run one at a time, so the service never uses more than its four connections.
- `npm run dev` starts it with `uv run --env-file .env -m uvicorn agent.service:app --port 8002`, beside the backend and the dashboard, through `concurrently`, so it works on Windows.
- The backend calls it from `sign_off_claim` as a background task, after the sign-off is committed. It doesn't wait for the payment. If the service can't be reached, it logs a warning and the sign-off stands. Catching `httpx.HTTPError` there is the one exception handler this needs. The next `uv run -m agent` then picks the claim up.

### Database

- **One engine.** `database.engine()` returns a SQLAlchemy engine: Postgres (`postgresql+psycopg`) when `DATABASE_URL` is set, else SQLite at `UNDERCOVER_DB` or `undercover.db`. On Postgres it sets `options=-c search_path=undercover`, `pool_size=4` and `max_overflow=0`, so every query is written once and runs on both.
- **Tables** are SQLAlchemy Core `Table`s on one `MetaData`, the same as today plus:
  - `sign_offs` (`claim_id`, `signed_off_by`, `signed_off_at`)
  - `payments` gains `signed_off_at`
  - `runs` gains an autoincrement `number` to find the latest run, in place of SQLite's `rowid`
  - The `claim_view` view becomes one Core `select` with the joins, written once in `main.py`.
- **Seeding** creates the `undercover` schema on Postgres if it's missing, drops and recreates the backend's own tables, and loads `data/`. It leaves the checkpointer's tables alone, so reseeding doesn't break a running agent service. Old threads are never read again, because every new attempt gets a new thread id. On startup the backend seeds if the `claims` table is missing.
- **Connections:** the backend uses at most 4, the agent service 4 and a `uv run -m agent` process 4, which makes 12 at most against Supabase's 15. The checkpointer uses a `psycopg_pool.ConnectionPool` with `max_size=4` and the lab's settings: `autocommit=True`, `prepare_threshold=0`, `row_factory=dict_row` and the `undercover` search path. `PostgresSaver.setup()` runs when the agent starts.
- **Tests** never set `DATABASE_URL` (the root `conftest.py` removes it) and run on SQLite. The agent's tests pass an `InMemorySaver` to the harness. A "restart" in a test builds a new graph on the same saver.
- `sqlalchemy` moves into the main dependencies with `uv add sqlalchemy`. Today it's only in the `server` group, which `uv sync` doesn't install.

### API

New and changed operations. The others are as in `docs/PLAN_HARNESS.md`.

| Operation | Route | What it does |
| --- | --- | --- |
| `work_out_payout` | `POST /api/claims/{claim_id}/payout` | Body `{benefit, lines: [{description, amount, quantity, kind, nights, hours}], paid_by_others}`, every field required. Applies the payout rules to the claim's policy and returns `{calculation, payout, needs_sign_off}`, with the limit from `settings`. Changes nothing |
| `get_claim` | `GET /api/claims/{claim_id}` | Also returns `sign_off`, `{signed_off_by, signed_off_at}` or `null`. `payment` gains `signed_off_at` |
| `record_decision` | `POST /api/claims/{claim_id}/decision` | An approval within the limit stays in progress. A repeat returns the claim |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | Returns the claim. Pays an approval in progress, recording who signed off and when. Moves it to `decided`. A repeat returns the claim |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | Records the sign-off, moves the claim to in progress, pays nothing, and asks the agent's service to carry on |
| `fail_claim` | `POST /api/claims/{claim_id}/failure` | 409 for a claim with a decision |

Rules the backend enforces: `work_out_payout` returns 422 for an unknown benefit or kind, or an amount below zero, and 404 for an unknown claim. Signing off is unchanged: a handler who can't sign off over the limit gets 403, and a claim not waiting for sign-off gets 409.

### Tracing in Langfuse

- Each `invoke` of the claim graph, first or carried on, gets a config with Langfuse's `CallbackHandler` and `metadata={"langfuse_session_id": "<claim id> <thread id>"}`, such as `CLM-1008 9f1c...`. All of one attempt's traces, before and after a pause, land in one session.
- One function in `harness.py` builds that config. It adds the handler only when `LANGFUSE_PUBLIC_KEY` is set, so tests and `npm run check` never reach Langfuse.
- The command line calls Langfuse's `flush()` before it exits. The service flushes in the background, as Langfuse does by default.

### The agent's instructions

- **Working a claim** gains, as goals: the payout comes from `work_out_payout`, which applies UnderCover's rules to the lines the agent judges covered, and the decision records the payout it returns. Recording the decision ends the agent's work: the system pays an approval, after a handler's sign-off when one is needed. The `pay_claim` paragraph goes.
- **Running the queue** is unchanged, except that a report may now say a claim is waiting for sign-off and will be paid once a handler signs off.

### The report line

As today, built from the backend's record, plus:

- `CLM-1008  approve  $2,240.00, waiting for sign-off`
- `CLM-1008  approve  $2,240.00, signed off by Dana Whitfield, paid`, when it's carried on after a sign-off
- `CLM-1001  approve  $420.00, payment pending`, when it's left in progress with a decision after an error. The next run pays it

The `not paid` case goes, because paying is now a step of the graph.

### Dashboard

- **A claim in progress with a decision** says "The agent is paying this claim.", and once it's signed off, "Signed off by Dana Whitfield at 10:42, waiting for payment."
- **A payment** shows "Paid $2,240.00, signed off by Dana Whitfield at 10:42".
- After signing off, the form disappears and the claim shows In progress until the agent pays it. The page already refreshes every two seconds.
- `dashboard/src/api.ts` gains the `sign_off` and `signed_off_at` fields. Nothing else in the dashboard changes.

### End-to-end tests

- `e2e/agent-stand-in.mjs` is a stand-in for the agent's service on port 8003. It records each `POST /claims/{id}/resume` and lists them at `GET /calls`. Playwright starts it as a web server, and the e2e backend gets `UNDERCOVER_AGENT=http://127.0.0.1:8003`, so the tests never reach the service that `npm run dev` starts.
- The sign-off test signs off `CLM-1020` on the dashboard, checks that the stand-in received `CLM-1020` and that the page shows In progress with the sign-off, then pays the claim through the API, standing in for the agent, and checks "Paid $1,350.00, signed off by Dana Whitfield at ...".

### How the criteria are checked

As in the earlier plans: API calls against `npm run dev`, and pages with the Playwright MCP server at `http://localhost:5173`. Supabase's tables and connections are checked with the Supabase MCP server, read-only. Tests never call a model. Only the criteria marked "Live" use the real model, on the default model. Every live run comes straight after `uv run -m backend.seed` and works at most five claims.

## Phase 1: The payout rules and tracing

Bring the payout rules into the backend as `backend/payout.py` and the `work_out_payout` operation, with the limit from `settings`. Give the claim agent a `work_out_payout` tool, still on today's `create_agent`, and update the claim instructions to match. Trace each claim in Langfuse with one session per claim and thread.

- [ ] pytest, `backend/payout.py`: the lab's worked example (POL-2201, baggage, a suitcase at $239.99 and three T-shirts at $74.97, $100 paid by others) gives the same calculation and payout as `week2day1_payout.py`. Also covered: the per-item limit, electronics with and without Electronics Plus, cash capped at $100, hotel nights by room, meals without receipts, the deductible, the benefit maximum capped at the trip cost, and a payout that can't go below zero
- [ ] pytest: `needs_sign_off` follows the limit in `settings`. With the limit changed to $500 in the test database, a payout of $600 needs sign-off
- [ ] `curl -s -X POST localhost:8000/api/claims/CLM-1001/payout` with one expense line returns `calculation`, `payout` and `needs_sign_off`. An unknown benefit or kind returns 422, a missing field returns 422, and `CLM-9999` returns 404
- [ ] The OpenAPI test passes with `work_out_payout`, which has no optional inputs
- [ ] The claim agent's tools are exactly `get_claim`, `get_policy`, `get_claim_history`, `search_documents`, `read_section`, `work_out_payout`, `record_decision` and `pay_claim`, each named after a backend operation (`pay_claim` goes in Phase 4)
- [ ] Stub model test: the stub calls `work_out_payout` with lines for CLM-1001, and the tool result step holds the calculation
- [ ] pytest: the tracing config for a claim carries the session id `"<claim id> <thread id>"`. It holds a Langfuse `CallbackHandler` only when `LANGFUSE_PUBLIC_KEY` is set
- [ ] `grep -rn evals backend agent dashboard/src` finds nothing
- [ ] Live: after reseeding, `uv run -m agent CLM-1001` decides the claim, and its steps show a `work_out_payout` call
- [ ] Live, through Langfuse's API with `uv run python -c ...`: a session named `CLM-1001 <its thread id>` exists and holds the claim's model calls
- [ ] `npm run check` passes

## Phase 2: Our records on Supabase

Rewrite `backend/database.py` and every query in `backend/main.py` in SQLAlchemy Core, with one engine chosen by `DATABASE_URL`, the `undercover` schema on Postgres and a pool of at most four. `npm run dev` passes `.env` to the backend. Reseeding works on both. No behavior changes in this phase.

- [ ] `uv add sqlalchemy` puts it in the main dependencies, and `uv sync` installs it
- [ ] The whole existing pytest suite passes unchanged on SQLite, and `grep -n "sqlite3" backend/*.py` finds nothing outside the engine's setup in `database.py`
- [ ] pytest: with `DATABASE_URL` unset, `engine()` is SQLite at `UNDERCOVER_DB`. With it set to a Postgres URL, `engine()` uses `postgresql+psycopg`, the `undercover` search path, `pool_size=4` and `max_overflow=0` (checked on the engine without connecting)
- [ ] The root `conftest.py` removes `DATABASE_URL`, so pytest passes even when the shell has it set
- [ ] `uv run --env-file .env -m backend.seed` prints "Seeded 25 claims, ..." into Supabase. Supabase MCP `list_tables` for the `undercover` schema shows `claims` with 25 rows, `documents` with 2 and `handlers` with 3. Running it a second time gives the same counts
- [ ] `uv run -m backend.seed` without `DATABASE_URL` still seeds `undercover.db`
- [ ] With `npm run dev`, `curl -s localhost:8000/api/claims` returns the 25 claims from Supabase, and a `start_claim`, `record_step` and `get_latest_run` walk-through behaves as before
- [ ] Browser: the queue, a claim and the instructions pages load from Supabase with no console errors
- [ ] Supabase MCP: `SELECT count(*) FROM pg_stat_activity WHERE usename = 'postgres'` with `npm run dev` running and the pages refreshing stays at 4 or fewer above the count before it started
- [ ] With `.env` moved out of the way, `npm run check` passes
- [ ] `npm run check` passes

## Phase 3: The backend's workflow, the agent's service address, and the dashboard

Change the states and operations as the design says. An approval stays in progress until it's paid. A sign-off records who and when, moves the claim to in progress and pays nothing. Repeats count as done. Add `backend/agent_service.py` and the call after a sign-off, the dashboard's new lines, and the e2e stand-in.

- [ ] pytest: an approval within the limit stays `in_progress` after `record_decision`, and `pay_claim` moves it to `decided` and returns the claim with its payment. A decline or a referral is `decided` straight away
- [ ] pytest: `record_decision` repeated with the same decision and payout returns 200 and the claim, unchanged, with one row in `decisions`. A different decision or payout returns 409. The same holds on a claim waiting for sign-off and on a decided claim
- [ ] pytest: `pay_claim` repeated with the same amount returns 200 and the claim, with one payment. A different amount returns 409. A held payout with no sign-off returns 403, before and after a repeat of its decision
- [ ] pytest: `sign_off_claim` on CLM-1002 held at $1,350 leaves it `in_progress` with `sign_off` set to Dana Whitfield and a time, and no payment. `pay_claim` then pays it, and the payment carries `signed_off_by` and `signed_off_at`. A second sign-off returns 409, and a handler without the authority gets 403
- [ ] pytest: `fail_claim` on a claim in progress with a decision returns 409 and changes nothing
- [ ] pytest, with `agent_service.resume_claim` replaced by a fake: a sign-off calls it once with the claim id, and at that moment the claim is already `in_progress` in the database. When the fake raises `httpx.ConnectError`, the sign-off still returns 200, it stands, and a warning is logged
- [ ] The OpenAPI test passes, and `pay_claim` and `sign_off_claim` return `Claim`
- [ ] vitest: a claim in progress with a decision shows "The agent is paying this claim.". A signed-off claim shows "Signed off by Dana Whitfield at ...", and a payment shows the handler and the time
- [ ] e2e: signing off CLM-1020 on the dashboard reaches the stand-in on port 8003 (`GET /calls` lists `CLM-1020`). The page shows In progress and the sign-off without a reload. After the test pays it through the API, the page shows Decided and "Paid $1,350.00, signed off by Dana Whitfield at ..."
- [ ] `grep -rn "8002\|UNDERCOVER_AGENT" backend` finds the address only in `backend/agent_service.py`
- [ ] `npm run check` passes

## Phase 4: The claim agent as a LangGraph graph

Replace the claim agent's `create_agent` and middleware with the hand-written graph: `ClaimState`, the `agent`, `tools`, `wait_for_sign_off` and `pay` nodes, the edges, the 30-call limit and the Postgres checkpointer. Remove the `pay_claim` tool and update the claim instructions. `work_claim(claim_id, graph)` starts a new attempt on a new thread and invokes the graph with `durability="sync"`.

- [ ] pytest: the graph has the nodes `agent`, `tools`, `wait_for_sign_off` and `pay`, and the edges in the design (checked through `graph.get_graph()`). `harness.py` no longer imports `create_agent` for the claim agent, or any claim middleware
- [ ] The claim agent's tools are exactly `get_claim`, `get_policy`, `get_claim_history`, `search_documents`, `read_section`, `work_out_payout` and `record_decision`
- [ ] Stub model test, within the limit: CLM-1001 is approved and paid $420.00 by the `pay` node, ends `decided`, and the report is `CLM-1001  approve  $420.00`. The stub got no call after `record_decision`
- [ ] Stub model test, a pause: CLM-1002 approved at $1,350 stops at `wait_for_sign_off`. `get_state(...).next` is `("wait_for_sign_off",)`, the interrupt holds the claim id and the payout, the claim is `waiting_for_sign_off` with no payment, and the report says waiting for sign-off
- [ ] Stub model test, steps: the steps are as before (each message, tool call, tool result and reading step), plus the payment as a `pay_claim` call and result
- [ ] Stub model test, refusals: a `read_section` of section 15 goes back to the model as "Refused with status 404: ..." and the claim carries on
- [ ] Stub model test: a stub that calls `get_claim` 31 times fails with an error after 30 model calls, and the claim goes back in the queue
- [ ] The existing failure tests pass on the graph: an error before a decision puts the claim back in the queue on attempt 1, and a second failure leaves it for a handler. Finishing without a decision fails with `NO_DECISION`
- [ ] pytest: the checkpointer built from a Postgres URL uses a pool of at most 4 with the lab's connection settings and the `undercover` search path (checked without connecting). Tests use `InMemorySaver`
- [ ] `backend/instructions/claim.md` describes the payout tool and the end of the agent's work as goals, and no longer mentions `pay_claim`. The instructions page shows it
- [ ] Live: after reseeding, `uv run -m agent CLM-1001` decides and pays the claim, and Supabase MCP shows checkpoints for its thread in `undercover.checkpoints`
- [ ] `npm run check` passes

## Phase 5: Picking claims back up: the service, the runs and the restarts

Add `carry_on`, the agent's service and the durable queue agent. `uv run -m agent` and `uv run -m agent CLM-1001` carry on first. `npm run dev` starts the service.

- [ ] Stub model test, a sign-off resumes the claim and pays it once: CLM-1002 pauses, the test signs it off through the API, and `carry_on("CLM-1002")` with a fresh graph on the same saver pays $1,350.00. The claim is `decided`, the payment names Dana Whitfield with the time, there's one payment, and the stub got no further call. A second `carry_on` changes nothing
- [ ] Stub model test, stopped partway: a stub that raises `KeyboardInterrupt` on its third call leaves CLM-1001 `in_progress` with attempt 1. `carry_on` on a fresh graph with a new stub continues on the same thread from the checkpoint, and the new stub's first prompt holds the earlier tool results. It ends decided and paid once, with attempts still 1 and one decision
- [ ] Stub model test, stopped between the decision and the payment: the claim stays `in_progress` with its decision. `carry_on` runs only `pay`, and the stub isn't called
- [ ] Stub model test, a repeat after a restart: with the graph stopped after `record_decision` ran but before its checkpoint was saved, carrying on repeats the call. The backend returns the claim, and there's one decision
- [ ] Stub model test, an error starts afresh: a stub that raises `RuntimeError` puts the claim back in the queue. The next `work_claim` makes attempt 2 on a new thread, and the old thread is never read
- [ ] Stub model test, an error after the decision: the claim stays in progress with the report `payment pending`, and the next run's `carry_on` pays it
- [ ] Stub model test: `run_queue` carries on a stopped claim and a signed-off claim before it starts its run, and neither counts as a new attempt
- [ ] Stub model test, a stopped queue run: a queue stub raises `KeyboardInterrupt` after the run has worked one claim of three. The next `run_queue` carries on the same run id with its cap and its `started` list, works the other two, and finishes that run with a summary. No second run is started
- [ ] pytest, the service with `TestClient`: `POST /claims/CLM-1002/resume` returns 202, the background task carries the claim on, and the claim is paid. The service's operations follow the API rules
- [ ] Command line, with the harness stubbed out: `uv run -m agent CLM-1001` carries on CLM-1001 when it's in progress, instead of refusing it
- [ ] `npm run dev` starts the backend on 8000, the agent's service on 8002 and the dashboard on 5173. `curl -s localhost:8002/health` returns ok
- [ ] Live: with `npm run dev` running and after reseeding, `uv run -m agent CLM-1008` pauses at the sign-off. Signing off through curl moves it to in progress, and within five seconds it's decided and paid, with the handler and the time
- [ ] `npm run check` passes

## Phase 6: A trial on five claims, and the docs

Run the brief's live checks from start to finish and bring the docs up to date.

- [ ] Live: after reseeding, with `npm run dev` running, `uv run -m agent --cap 5` on the default model works five claims and prints a report line for each, then the summary
- [ ] Live, in the browser: a claim over the limit shows Waiting for sign-off. Signed off on the dashboard through the Playwright MCP server, it shows In progress, then within five seconds Decided, with "Paid $..., signed off by <handler> at <time>"
- [ ] Live: during the run, Supabase MCP shows at most 12 rows in `pg_stat_activity` whose user is `postgres`
- [ ] Live, a kill: after reseeding, start `uv run -m agent CLM-1003` in the background. Once the claim has three or more steps, stop the process with `taskkill /F /T` on its process tree. The claim is `in_progress` with attempts 1. The next `uv run -m agent CLM-1003` carries on with the same `thread_id`, and afterwards the attempts are still 1 and there's one decision
- [ ] Live, through Langfuse's API: the session of the claim that was held has traces from before and after the sign-off
- [ ] `docs/SPEC.md`: "Working the queue on its own" describes the pause for sign-off, the claim being picked back up and paid after the sign-off, in progress until paid, and stopped claims carrying on. Its Rules are unchanged
- [ ] `docs/TECH_STACK.md`: Supabase through SQLAlchemy Core with `DATABASE_URL`, the claim graph with the Postgres checkpointer, the agent's service and `UNDERCOVER_AGENT`, Langfuse, and the four parts of the agent
- [ ] `docs/PROCESS.md`: `npm run dev` starts the agent's service too, and the tests need no `.env`
- [ ] `docs/STATUS.md`: what's built, how to run and reseed on Supabase, and the time and decisions of the live run
- [ ] `docs/STATUS.md` has a section on what must be done before production. It says that the agent's service has no authentication, so the backend's call to it must be authenticated before it moves to the cloud. It also says that checkpoints hold claim details, which are personal data, so old threads need a retention and clean-up policy before production
- [ ] With `.env` moved out of the way, `npm run check` passes

## Not in this plan

- Rejecting a held payout. A handler can only sign off for now, as the brief says.
- Moving the agent's service or the backend to the cloud, which comes next month.
- Working claims in parallel, or running the queue from the dashboard.
- Scoring the agent against `data/evals/`.
- Authenticating the backend's call to the agent's service. The service has no authentication. That's acceptable while it runs on a handler's own machine, but before it moves to the cloud, the backend's call to it must be authenticated, and the service must refuse a call that isn't.
- A retention and clean-up policy for checkpoints. Checkpoints hold the claim details the agent worked from, and those are personal data. Old threads stay in `undercover.checkpoints` and the tables beside it, and reseeding doesn't remove them. Before production, they need a retention policy saying how long a thread is kept after its claim is decided, and a clean-up that applies it.
- Stopping a `uv run -m agent` run and the service from carrying on the same claim at the same moment. The service only picks up signed-off claims, and a repeat of the payment counts as done, so the worst case is a repeated step on the claim page.
