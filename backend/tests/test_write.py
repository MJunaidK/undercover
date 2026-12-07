from typing import Any

import pytest
from fastapi.testclient import TestClient

CLAIM = "CLM-1001"
REASON = "The delay was long enough and the receipts match the covered costs."
SECTION = "Section 3, Trip Delay"


def start(client: TestClient, claim_id: str = CLAIM):
    return client.post(f"/api/claims/{claim_id}/start")


def decide(client: TestClient, outcome: str, payout: float, claim_id: str = CLAIM):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "outcome": outcome,
            "payout": payout,
            "reason": REASON,
            "policy_section": SECTION,
        },
    )


def pay(client: TestClient, amount: float, claim_id: str = CLAIM):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def sign_off(client: TestClient, handler_id: str, claim_id: str = CLAIM):
    return client.post(
        f"/api/claims/{claim_id}/sign-off", json={"handler_id": handler_id}
    )


def fail(client: TestClient, message: str = "The run broke", claim_id: str = CLAIM):
    return client.post(f"/api/claims/{claim_id}/failure", json={"message": message})


def claim(client: TestClient, claim_id: str = CLAIM) -> dict[str, Any]:
    return client.get(f"/api/claims/{claim_id}").json()


def test_start_moves_waiting_to_in_progress(client: TestClient):
    response = start(client)
    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"
    assert claim(client)["status"] == "in_progress"


def test_start_twice_returns_409(client: TestClient):
    start(client)
    assert start(client).status_code == 409


def test_writes_to_an_unknown_claim_return_404(client: TestClient):
    unknown = "CLM-0000"
    assert start(client, unknown).status_code == 404
    assert decide(client, "decline", 0, unknown).status_code == 404
    assert pay(client, 1, unknown).status_code == 404
    assert sign_off(client, "HND-01", unknown).status_code == 404
    assert fail(client, claim_id=unknown).status_code == 404
    step = {"tool": "get_claim", "input": "{}", "output": "{}"}
    assert client.post(f"/api/claims/{unknown}/steps", json=step).status_code == 404


@pytest.mark.parametrize("outcome", ["decline", "refer"])
def test_decline_and_refer_decide_the_claim_with_no_payout(
    client: TestClient, outcome: str
):
    start(client)
    assert decide(client, outcome, 0).status_code == 200
    stored = claim(client)
    assert stored["status"] == "decided"
    assert stored["decision"]["outcome"] == outcome
    assert stored["decision"]["payout"] == 0
    assert stored["payment"] is None


@pytest.mark.parametrize(
    ("outcome", "payout"), [("approve", 420.0), ("decline", 0), ("refer", 0)]
)
def test_decision_returns_the_explanation_and_section_as_stored(
    client: TestClient, outcome: str, payout: float
):
    start(client)
    decide(client, outcome, payout)
    decision = claim(client)["decision"]
    assert decision["reason"] == REASON
    assert decision["policy_section"] == SECTION
    assert decision["decided_at"]


def test_decide_needs_a_claim_in_progress(client: TestClient):
    assert decide(client, "decline", 0).status_code == 409
    start(client)
    decide(client, "decline", 0)
    assert decide(client, "refer", 0).status_code == 409


def test_approval_within_the_limit_stays_in_progress_until_paid(client: TestClient):
    start(client)
    decide(client, "approve", 420.0)
    assert claim(client)["status"] == "in_progress"
    response = pay(client, 420.0)
    assert response.status_code == 200
    paid = claim(client)
    assert paid["status"] == "decided"
    assert paid["payment"]["amount"] == 420.0
    assert paid["payment"]["paid_at"]
    assert paid["sign_off"] is None


def test_payout_of_exactly_the_limit_needs_no_sign_off(client: TestClient):
    start(client)
    decide(client, "approve", 1000.0)
    assert claim(client)["status"] == "in_progress"
    assert pay(client, 1000.0).status_code == 200


def test_pay_with_a_different_amount_returns_409(client: TestClient):
    start(client)
    decide(client, "approve", 420.0)
    assert pay(client, 400.0).status_code == 409
    assert pay(client, 420.01).status_code == 409
    after = claim(client)
    assert after["payment"] is None
    assert after["status"] == "in_progress"


def test_pay_twice_returns_409_and_the_amount_does_not_change(client: TestClient):
    start(client)
    decide(client, "approve", 420.0)
    pay(client, 420.0)
    first = claim(client)["payment"]
    assert pay(client, 420.0).status_code == 409
    assert pay(client, 100.0).status_code == 409
    assert claim(client)["payment"] == first


@pytest.mark.parametrize("outcome", ["decline", "refer"])
def test_pay_on_a_claim_that_was_not_approved_returns_409(
    client: TestClient, outcome: str
):
    start(client)
    decide(client, outcome, 0)
    assert pay(client, 100.0).status_code == 409
    assert claim(client)["payment"] is None


def test_pay_on_a_claim_with_no_decision_returns_409(client: TestClient):
    start(client)
    assert pay(client, 100.0).status_code == 409
    assert claim(client)["payment"] is None


def test_pay_on_a_waiting_claim_returns_409(client: TestClient):
    assert pay(client, 100.0).status_code == 409


def test_approval_over_the_limit_awaits_sign_off(client: TestClient):
    start(client)
    decide(client, "approve", 1250.0)
    assert claim(client)["status"] == "awaiting_signoff"


@pytest.mark.parametrize("amount", [1250.0, 1.0, 1000.0])
def test_payment_over_the_limit_is_blocked_whatever_the_amount(
    client: TestClient, amount: float
):
    start(client)
    decide(client, "approve", 1250.0)
    assert pay(client, amount).status_code == 409
    blocked = claim(client)
    assert blocked["payment"] is None
    assert blocked["status"] == "awaiting_signoff"


def test_sign_off_releases_the_payment(client: TestClient):
    start(client)
    decide(client, "approve", 1250.0)
    response = sign_off(client, "HND-02")
    assert response.status_code == 200
    done = claim(client)
    assert done["status"] == "decided"
    assert done["sign_off"]["handler_id"] == "HND-02"
    assert done["sign_off"]["handler_name"] == "Marcus Oyelaran"
    assert done["sign_off"]["signed_off_at"]
    assert done["payment"]["amount"] == 1250.0
    assert pay(client, 1250.0).status_code == 409


def test_sign_off_by_an_unknown_handler_returns_404(client: TestClient):
    start(client)
    decide(client, "approve", 1250.0)
    assert sign_off(client, "HND-99").status_code == 404
    assert claim(client)["status"] == "awaiting_signoff"


def test_sign_off_on_a_claim_not_awaiting_it_returns_409(client: TestClient):
    assert sign_off(client, "HND-01").status_code == 409
    start(client)
    decide(client, "approve", 420.0)
    assert sign_off(client, "HND-01").status_code == 409
    pay(client, 420.0)
    assert sign_off(client, "HND-01").status_code == 409
    assert claim(client)["sign_off"] is None


def test_fail_returns_the_claim_to_waiting_and_keeps_its_steps(client: TestClient):
    start(client)
    step = {"tool": "get_claim", "input": '{"claim_id": "CLM-1001"}', "output": "{}"}
    client.post(f"/api/claims/{CLAIM}/steps", json=step)
    response = fail(client, "The model timed out")
    assert response.status_code == 200
    failed = claim(client)
    assert failed["status"] == "waiting"
    assert failed["failure"] == "The model timed out"
    assert [s["tool"] for s in failed["steps"]] == ["get_claim"]
    listed = {c["claim_id"]: c for c in client.get("/api/claims").json()}
    assert listed[CLAIM]["failure"] == "The model timed out"


def test_start_clears_the_failure_and_keeps_the_steps(client: TestClient):
    start(client)
    client.post(
        f"/api/claims/{CLAIM}/steps",
        json={"tool": "get_claim", "input": "{}", "output": "{}"},
    )
    fail(client)
    assert start(client).status_code == 200
    restarted = claim(client)
    assert restarted["failure"] is None
    assert len(restarted["steps"]) == 1


def test_fail_drops_an_approval_that_was_never_paid(client: TestClient):
    start(client)
    decide(client, "approve", 420.0)
    fail(client, "The approved payment was not made")
    failed = claim(client)
    assert failed["status"] == "waiting"
    assert failed["decision"] is None


def test_fail_on_a_claim_not_in_progress_returns_409(client: TestClient):
    assert fail(client, claim_id="CLM-1001").status_code == 409
    start(client, "CLM-1002")
    decide(client, "decline", 0, "CLM-1002")
    assert fail(client, claim_id="CLM-1002").status_code == 409
    start(client, "CLM-1003")
    decide(client, "approve", 1250.0, "CLM-1003")
    assert fail(client, claim_id="CLM-1003").status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"outcome": "decline", "payout": 0, "reason": "", "policy_section": SECTION},
        {"outcome": "decline", "payout": 0, "reason": REASON, "policy_section": ""},
        {"outcome": "refer", "payout": 0, "reason": REASON},
        {
            "outcome": "approve",
            "payout": 0,
            "reason": REASON,
            "policy_section": SECTION,
        },
        {
            "outcome": "decline",
            "payout": 5,
            "reason": REASON,
            "policy_section": SECTION,
        },
        {
            "outcome": "approve",
            "payout": -5,
            "reason": REASON,
            "policy_section": SECTION,
        },
        {"outcome": "maybe", "payout": 0, "reason": REASON, "policy_section": SECTION},
    ],
)
def test_invalid_decisions_return_422(client: TestClient, body: dict[str, Any]):
    start(client)
    assert client.post(f"/api/claims/{CLAIM}/decision", json=body).status_code == 422
    assert claim(client)["decision"] is None


def test_invalid_payment_failure_and_step_bodies_return_422(client: TestClient):
    start(client)
    assert client.post(f"/api/claims/{CLAIM}/payment", json={}).status_code == 422
    assert (
        client.post(f"/api/claims/{CLAIM}/failure", json={"message": ""}).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/claims/{CLAIM}/steps", json={"tool": "get_claim"}
        ).status_code
        == 422
    )


def test_add_step_appends_steps_in_order_with_a_time(client: TestClient):
    start(client)
    for tool in ("get_claim", "get_policy", "get_customer"):
        response = client.post(
            f"/api/claims/{CLAIM}/steps",
            json={"tool": tool, "input": f"input {tool}", "output": f"output {tool}"},
        )
        assert response.status_code == 200
        assert response.json()["at"]
    steps = claim(client)["steps"]
    assert [s["tool"] for s in steps] == ["get_claim", "get_policy", "get_customer"]
    assert steps[1]["input"] == "input get_policy"
    assert steps[1]["output"] == "output get_policy"
    assert steps[0]["id"] < steps[1]["id"] < steps[2]["id"]
    assert all(s["at"] for s in steps)


def test_amounts_are_rounded_to_cents(client: TestClient):
    start(client)
    decide(client, "approve", 420.004)
    assert claim(client)["decision"]["payout"] == 420.0
    assert pay(client, 419.996).status_code == 200


def test_the_first_failure_returns_the_claim_to_waiting_and_counts_it(
    client: TestClient,
):
    start(client)
    fail(client, "The model timed out")
    failed = claim(client)
    assert failed["status"] == "waiting"
    assert failed["failed_attempts"] == 1
    start(client)
    restarted = claim(client)
    assert restarted["failure"] is None
    assert restarted["failed_attempts"] == 1


def test_the_second_failure_leaves_the_claim_for_a_handler(client: TestClient):
    start(client)
    client.post(
        f"/api/claims/{CLAIM}/steps",
        json={"tool": "get_claim", "input": "{}", "output": "{}"},
    )
    fail(client, "First failure")
    start(client)
    assert fail(client, "Second failure").status_code == 200
    left = claim(client)
    assert left["status"] == "left_for_handler"
    assert left["failed_attempts"] == 2
    assert left["failure"] == "Second failure"
    assert len(left["steps"]) == 1
    assert start(client).status_code == 409
    listed = {c["claim_id"]: c for c in client.get("/api/claims").json()}[CLAIM]
    assert listed["status"] == "left_for_handler"
    assert listed["failed_attempts"] == 2


@pytest.mark.parametrize(
    ("outcome", "payout"), [("approve", 420.0), ("decline", 0), ("refer", 0)]
)
def test_a_claim_is_never_decided_twice(
    client: TestClient, outcome: str, payout: float
):
    start(client)
    assert decide(client, outcome, payout).status_code == 200
    first = claim(client)["decision"]
    assert decide(client, "decline", 0).status_code == 409
    assert decide(client, "approve", 100.0).status_code == 409
    assert claim(client)["decision"] == first
