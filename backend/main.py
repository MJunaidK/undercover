"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from backend.db import BACKEND_DIR, DATA_DIR, init_db, read
from backend.models import (
    Claim,
    ClaimSummary,
    Customer,
    Handler,
    Plan,
    Policy,
)

CLAIM_SQL = """
SELECT claims.*, customers.name AS customer_name
FROM claims JOIN customers USING (customer_id)
"""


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
    "/api/instructions",
    operation_id="get_instructions",
    response_class=PlainTextResponse,
)
def get_instructions() -> str:
    """Get the agent's instructions as text."""
    return (BACKEND_DIR / "instructions.md").read_text(encoding="utf-8")


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[Handler]:
    """List the claims handlers."""
    with read() as db:
        rows = db.execute("SELECT * FROM handlers ORDER BY handler_id").fetchall()
    return [Handler.model_validate(dict(row)) for row in rows]
