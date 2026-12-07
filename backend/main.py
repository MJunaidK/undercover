"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import NoReturn

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from backend import documents
from backend.db import BACKEND_DIR, DATA_DIR, init_db, load_json, read, write
from backend.models import (
    Claim,
    ClaimSummary,
    Customer,
    DecisionInput,
    FailureInput,
    Handler,
    PaymentInput,
    Plan,
    Policy,
    Run,
    RunInput,
    SectionHit,
    SectionRef,
    SectionText,
    SignOffInput,
    Status,
    Step,
    StepInput,
    SummaryInput,
    TodosInput,
)

CLAIM_SQL = """
SELECT claims.*, customers.name AS customer_name
FROM claims JOIN customers USING (customer_id)
"""

MAX_ATTEMPTS = 2
INSTRUCTIONS_DIR = BACKEND_DIR / "instructions"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def summary_of(row: sqlite3.Row) -> ClaimSummary:
    return ClaimSummary.model_validate(dict(row))


def claim_of(db: sqlite3.Connection, row: sqlite3.Row) -> Claim:
    steps = db.execute(
        "SELECT id, at, tool, input, output FROM steps WHERE claim_id = ? ORDER BY id",
        (row["claim_id"],),
    ).fetchall()
    decision = (
        {
            "outcome": row["outcome"],
            "payout": row["payout"],
            "reason": row["reason"],
            "policy_section": row["policy_section"],
            "decided_at": row["decided_at"],
        }
        if row["outcome"]
        else None
    )
    payment = (
        {"amount": row["paid_amount"], "paid_at": row["paid_at"]}
        if row["paid_at"]
        else None
    )
    sign_off = (
        {
            "handler_id": row["signed_off_by"],
            "handler_name": row["signed_off_by_name"],
            "signed_off_at": row["signed_off_at"],
        }
        if row["signed_off_at"]
        else None
    )
    return Claim.model_validate(
        {
            **dict(row),
            "items": json.loads(row["items"]),
            "documents": json.loads(row["documents"]),
            "decision": decision,
            "payment": payment,
            "sign_off": sign_off,
            "steps": [dict(step) for step in steps],
        }
    )


def load_claim(db: sqlite3.Connection, claim_id: str) -> Claim:
    row = db.execute(CLAIM_SQL + " WHERE claim_id = ?", (claim_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"Unknown claim {claim_id}")
    return claim_of(db, row)


def run_of(row: sqlite3.Row) -> Run:
    return Run.model_validate({**dict(row), "todos": json.loads(row["todos"])})


def load_run(db: sqlite3.Connection, run_id: int) -> Run:
    row = db.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"Unknown run {run_id}")
    return run_of(row)


def known_sections(document: str) -> list[documents.Section]:
    if document not in documents.DOCUMENTS:
        raise HTTPException(404, f"Unknown document {document}")
    return documents.sections(document)


def conflict(message: str) -> NoReturn:
    raise HTTPException(409, message)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def payout_limit() -> float:
    return load_json("company.json")["payout_approval_limit"]


def status_after(decision: DecisionInput) -> Status:
    if decision.outcome != "approve":
        return "decided"
    return "awaiting_signoff" if decision.payout > payout_limit() else "in_progress"


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[ClaimSummary]:
    """List every claim in the queue with its status."""
    with read() as db:
        rows = db.execute(CLAIM_SQL + " ORDER BY claim_id").fetchall()
    return [summary_of(row) for row in rows]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> Claim:
    """Get one claim in full, with its decision and steps."""
    with read() as db:
        return load_claim(db, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> Policy:
    """Get a policy with its plan's limits."""
    with read() as db:
        row = db.execute(
            "SELECT data FROM policies WHERE policy_id = ?", (policy_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, f"Unknown policy {policy_id}")
        policy = json.loads(row["data"])
        plan = db.execute(
            "SELECT data FROM plans WHERE plan = ?", (policy["plan"],)
        ).fetchone()
    return Policy.model_validate(
        {**policy, "plan": Plan.model_validate_json(plan["data"])}
    )


@app.get("/api/customers/{customer_id}", operation_id="get_customer")
def get_customer(customer_id: str) -> Customer:
    """Get a customer with their claim history."""
    with read() as db:
        row = db.execute(
            "SELECT data FROM customers WHERE customer_id = ?", (customer_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(404, f"Unknown customer {customer_id}")
    return Customer.model_validate_json(row["data"])


@app.get(
    "/api/policy-wording",
    operation_id="get_policy_wording",
    response_class=PlainTextResponse,
)
def get_policy_wording() -> str:
    """Get the policy wording as text."""
    return (DATA_DIR / "policy_wording.md").read_text(encoding="utf-8")


@app.get(
    "/api/instructions/queue",
    operation_id="get_queue_instructions",
    response_class=PlainTextResponse,
)
def get_queue_instructions() -> str:
    """Get the instructions for the agent that runs the queue, as text."""
    return (INSTRUCTIONS_DIR / "queue.md").read_text(encoding="utf-8")


@app.get(
    "/api/instructions/claim",
    operation_id="get_claim_instructions",
    response_class=PlainTextResponse,
)
def get_claim_instructions() -> str:
    """Get the instructions for the agent that works a claim, as text."""
    return (INSTRUCTIONS_DIR / "claim.md").read_text(encoding="utf-8")


@app.get("/api/documents/search", operation_id="search_documents")
def search_documents(query: str) -> list[SectionHit]:
    """Find the sections of the wording and the manual that match a query."""
    return documents.search(query)


@app.get("/api/documents/{document}/sections", operation_id="list_sections")
def list_sections(document: str) -> list[SectionRef]:
    """List the sections of the policy wording or the claims manual."""
    return [section.ref() for section in known_sections(document)]


@app.get("/api/documents/{document}/sections/{section}", operation_id="read_section")
def read_section(document: str, section: str) -> SectionText:
    """Read one section of the policy wording or the claims manual in full."""
    for found in known_sections(document):
        if found.number == section:
            return SectionText(**found.ref().model_dump(), text=found.text)
    raise HTTPException(404, f"Unknown section {section} of {document}")


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[Handler]:
    """List the claims handlers."""
    with read() as db:
        rows = db.execute("SELECT * FROM handlers ORDER BY handler_id").fetchall()
    return [Handler.model_validate(dict(row)) for row in rows]


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> Claim:
    """Move a waiting claim to in progress and clear its last failure."""
    with write() as db:
        claim = load_claim(db, claim_id)
        if claim.status != "waiting":
            conflict(f"Claim {claim_id} is {claim.status}, not waiting")
        db.execute(
            "UPDATE claims SET status = 'in_progress', failure = NULL "
            "WHERE claim_id = ?",
            (claim_id,),
        )
        return load_claim(db, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="add_step")
def add_step(claim_id: str, step: StepInput) -> Step:
    """Record a step the agent took on a claim."""
    with write() as db:
        load_claim(db, claim_id)
        row = db.execute(
            "INSERT INTO steps (claim_id, at, tool, input, output) "
            "VALUES (?, ?, ?, ?, ?) RETURNING id, at, tool, input, output",
            (claim_id, now(), step.tool, step.input, step.output),
        ).fetchone()
    return Step.model_validate(dict(row))


@app.post("/api/claims/{claim_id}/decision", operation_id="decide_claim")
def decide_claim(claim_id: str, decision: DecisionInput) -> Claim:
    """Record approve, decline or refer on a claim that is in progress."""
    with write() as db:
        claim = load_claim(db, claim_id)
        if claim.status != "in_progress":
            conflict(f"Claim {claim_id} is {claim.status}, not in progress")
        if claim.decision:
            conflict(f"Claim {claim_id} already has a decision")
        db.execute(
            "UPDATE claims SET status = ?, outcome = ?, payout = ?, reason = ?, "
            "policy_section = ?, decided_at = ? WHERE claim_id = ?",
            (
                status_after(decision),
                decision.outcome,
                decision.payout,
                decision.reason,
                decision.policy_section,
                now(),
                claim_id,
            ),
        )
        return load_claim(db, claim_id)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: PaymentInput) -> Claim:
    """Pay an approved claim its payout; over the limit it waits for sign-off."""
    with write() as db:
        claim = load_claim(db, claim_id)
        decision = claim.decision
        if claim.payment:
            conflict(f"Claim {claim_id} is already paid")
        if decision is None or decision.outcome != "approve":
            conflict(f"Claim {claim_id} has no approved payout")
        if decision.payout > payout_limit():
            conflict(f"Claim {claim_id} needs a handler's sign-off before it is paid")
        if payment.amount != decision.payout:
            conflict(f"The approved payout is ${decision.payout:,.2f}")
        db.execute(
            "UPDATE claims SET status = 'decided', paid_amount = ?, paid_at = ? "
            "WHERE claim_id = ?",
            (payment.amount, now(), claim_id),
        )
        return load_claim(db, claim_id)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, sign_off: SignOffInput) -> Claim:
    """Let a handler sign off an over-limit payout, which then pays it."""
    with write() as db:
        claim = load_claim(db, claim_id)
        handler = db.execute(
            "SELECT name FROM handlers WHERE handler_id = ?", (sign_off.handler_id,)
        ).fetchone()
        if handler is None:
            raise HTTPException(404, f"Unknown handler {sign_off.handler_id}")
        if claim.status != "awaiting_signoff":
            conflict(f"Claim {claim_id} is {claim.status}, not awaiting sign-off")
        at = now()
        db.execute(
            "UPDATE claims SET status = 'decided', paid_amount = payout, "
            "paid_at = ?, signed_off_by = ?, signed_off_by_name = ?, "
            "signed_off_at = ? WHERE claim_id = ?",
            (at, sign_off.handler_id, handler["name"], at, claim_id),
        )
        return load_claim(db, claim_id)


@app.post("/api/claims/{claim_id}/failure", operation_id="fail_claim")
def fail_claim(claim_id: str, failure: FailureInput) -> Claim:
    """Record why a run failed; the second failure leaves the claim for a handler."""
    with write() as db:
        claim = load_claim(db, claim_id)
        if claim.status != "in_progress":
            conflict(f"Claim {claim_id} is {claim.status}, not in progress")
        attempts = claim.failed_attempts + 1
        status = "left_for_handler" if attempts >= MAX_ATTEMPTS else "waiting"
        db.execute(
            "UPDATE claims SET status = ?, failed_attempts = ?, failure = ?, "
            "outcome = NULL, payout = NULL, reason = NULL, policy_section = NULL, "
            "decided_at = NULL WHERE claim_id = ?",
            (status, attempts, failure.message, claim_id),
        )
        return load_claim(db, claim_id)


@app.post("/api/runs", operation_id="start_run")
def start_run(run: RunInput) -> Run:
    """Start a run of the agent that may work up to a cap of claims."""
    with write() as db:
        row = db.execute(
            "INSERT INTO runs (cap, started_at) VALUES (?, ?) RETURNING *",
            (run.cap, now()),
        ).fetchone()
    return run_of(row)


@app.get("/api/runs/current", operation_id="get_current_run")
def get_current_run() -> Run | None:
    """Get the latest run, or null when there has been none."""
    with read() as db:
        row = db.execute("SELECT * FROM runs ORDER BY run_id DESC LIMIT 1").fetchone()
    return run_of(row) if row else None


@app.put("/api/runs/{run_id}/todos", operation_id="update_todos")
def update_todos(run_id: int, body: TodosInput) -> Run:
    """Replace a run's to-do list."""
    with write() as db:
        load_run(db, run_id)
        db.execute(
            "UPDATE runs SET todos = ? WHERE run_id = ?",
            (json.dumps([todo.model_dump() for todo in body.todos]), run_id),
        )
        return load_run(db, run_id)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, body: SummaryInput) -> Run:
    """Close a run with its summary for the handlers."""
    with write() as db:
        if load_run(db, run_id).finished_at:
            conflict(f"Run {run_id} is already finished")
        db.execute(
            "UPDATE runs SET finished_at = ?, summary = ? WHERE run_id = ?",
            (now(), body.summary, run_id),
        )
        return load_run(db, run_id)
