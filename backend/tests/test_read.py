from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import DATA_DIR


def test_list_claims(client: TestClient):
    claims = client.get("/api/claims").json()
    ids = [claim["claim_id"] for claim in claims]
    assert len(claims) == 25
    assert ids == sorted(ids)
    assert {claim["status"] for claim in claims} == {"waiting"}
    assert claims[0]["customer_name"] == "Maya Patel"
    assert claims[0]["failure"] is None


def test_get_claim(client: TestClient):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["claim_id"] == "CLM-1001"
    assert claim["policy_id"] == "POL-2001"
    assert claim["amount_claimed"] == 420.0
    assert "Meridian Air" in claim["story"]
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["decision"] is None
    assert claim["payment"] is None
    assert claim["sign_off"] is None
    assert claim["steps"] == []


def test_get_policy(client: TestClient):
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["customer_id"] == "CUS-3001"
    assert policy["plan"]["plan"] == "premium"
    assert policy["plan"]["trip_delay_waiting_hours"] == 6
    assert policy["plan"]["per_item_limit"] == 300.0
    assert policy["add_ons"] == []
    assert policy["trip"]["destination"] == "Rome, Italy"


def test_get_customer_has_history_and_no_contact_details(client: TestClient):
    customer = client.get("/api/customers/CUS-3001").json()
    assert customer["name"] == "Maya Patel"
    assert customer["previous_claims"][0]["claim_id"] == "CLM-0412"
    assert customer["previous_claims"][0]["amount_paid"] == 140.0
    assert {"email", "phone", "date_of_birth", "address"}.isdisjoint(customer)


def test_get_policy_wording(client: TestClient):
    response = client.get("/api/policy-wording")
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text == (DATA_DIR / "policy_wording.md").read_text(encoding="utf-8")


def test_the_two_sets_of_instructions_are_served_as_text(client: TestClient):
    folder = Path(__file__).parents[1] / "instructions"
    for name in ("queue", "claim"):
        response = client.get(f"/api/instructions/{name}")
        assert response.headers["content-type"].startswith("text/plain")
        assert response.text == (folder / f"{name}.md").read_text(encoding="utf-8")
    assert client.get("/api/instructions/queue").text.startswith(
        "# UnderCover Agent: running the queue"
    )
    assert client.get("/api/instructions/claim").text.startswith(
        "# UnderCover Agent: working a claim"
    )


def test_the_old_instructions_route_is_gone(client: TestClient):
    assert client.get("/api/instructions").status_code == 404


def test_list_handlers(client: TestClient):
    handlers = client.get("/api/handlers").json()
    assert [handler["handler_id"] for handler in handlers] == [
        "HND-01",
        "HND-02",
        "HND-03",
    ]
    assert handlers[0] == {
        "handler_id": "HND-01",
        "name": "Dana Whitfield",
        "role": "Senior Claims Handler",
    }


def test_unknown_ids_return_404(client: TestClient):
    for path in (
        "/api/claims/CLM-0000",
        "/api/policies/POL-0000",
        "/api/customers/CUS-0000",
    ):
        assert client.get(path).status_code == 404
