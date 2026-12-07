import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import SystemMessage

from agent import main
from agent.tests.stubs import (
    BrokenModel,
    StubModel,
    call,
    decide,
    forever,
    say,
    stub,
    use,
)

CLAIM = "CLM-1001"
READS = [
    use(call("get_claim", claim_id=CLAIM)),
    use(call("get_policy", policy_id="POL-2001")),
    use(call("get_customer", customer_id="CUS-3001")),
    use(call("get_policy_wording")),
]


def claim(api: TestClient) -> dict[str, Any]:
    return api.get(f"/api/claims/{CLAIM}").json()


def test_the_agent_has_exactly_six_tools():
    names = {tool.name for tool in main.TOOLS}
    assert names == {
        "get_claim",
        "get_policy",
        "get_customer",
        "get_policy_wording",
        "decide_claim",
        "pay_claim",
    }
    assert len(main.TOOLS) == 6


def test_approval_within_the_limit_is_paid_and_decided(api: TestClient):
    model = stub(
        *READS,
        decide(CLAIM, "approve", 420.0),
        use(call("pay_claim", claim_id=CLAIM, amount=420.0)),
        say("Done."),
    )
    result = main.run(CLAIM, "thread-1", model)
    stored = claim(api)
    assert stored["status"] == "decided"
    assert stored["decision"]["outcome"] == "approve"
    assert stored["decision"]["payout"] == 420.0
    assert stored["decision"]["reason"]
    assert stored["decision"]["policy_section"]
    assert stored["payment"]["amount"] == 420.0
    assert stored["failure"] is None
    assert [step["tool"] for step in stored["steps"]] == [
        "get_claim",
        "get_policy",
        "get_customer",
        "get_policy_wording",
        "decide_claim",
        "pay_claim",
    ]
    assert result == "CLM-1001: approve $420.00, decided"


def test_steps_hold_each_tool_call_and_its_result(api: TestClient):
    main.run(CLAIM, "thread-1", stub(*READS, decide(CLAIM, "decline", 0), say("Done.")))
    steps = claim(api)["steps"]
    assert '"policy_id": "POL-2001"' in steps[1]["input"]
    assert '"plan"' in steps[1]["output"]
    assert "Policy Wording" in steps[3]["output"]
    assert steps[4]["tool"] == "decide_claim"
    assert all(step["at"] for step in steps)


def test_an_over_limit_payment_is_blocked_and_the_run_still_finishes(api: TestClient):
    model = stub(
        decide(CLAIM, "approve", 1250.0),
        use(call("pay_claim", claim_id=CLAIM, amount=1250.0)),
        say("Waiting for sign-off."),
    )
    result = main.run(CLAIM, "thread-1", model)
    stored = claim(api)
    assert stored["status"] == "awaiting_signoff"
    assert stored["payment"] is None
    assert stored["failure"] is None
    assert "Error 409" in stored["steps"][-1]["output"]
    assert result == "CLM-1001: approve $1,250.00, awaiting_signoff"


def test_an_over_limit_approval_that_is_not_paid_is_not_a_failure(api: TestClient):
    main.run(CLAIM, "thread-1", stub(decide(CLAIM, "approve", 1250.0), say("Done.")))
    stored = claim(api)
    assert stored["status"] == "awaiting_signoff"
    assert stored["failure"] is None


def test_a_run_that_never_stops_ends_at_the_step_limit(api: TestClient):
    result = main.run(CLAIM, "thread-1", forever())
    stored = claim(api)
    assert stored["status"] == "waiting"
    assert f"limit of {main.STEP_LIMIT} steps" in stored["failure"]
    assert len(stored["steps"]) > 5
    assert "failed" in result


def test_a_model_error_is_recorded_as_the_failure(api: TestClient):
    result = main.run(CLAIM, "thread-1", BrokenModel(messages=iter(())))
    stored = claim(api)
    assert stored["status"] == "waiting"
    assert stored["failure"] == "RuntimeError: model unavailable"
    assert result == "CLM-1001: failed, RuntimeError: model unavailable"


def test_a_run_that_records_no_decision_is_a_failure(api: TestClient):
    main.run(
        CLAIM,
        "thread-1",
        stub(use(call("get_claim", claim_id=CLAIM)), say("I am done.")),
    )
    stored = claim(api)
    assert stored["status"] == "waiting"
    assert stored["failure"] == "The agent ended without recording a decision"
    assert len(stored["steps"]) == 1


def test_an_approval_that_is_not_paid_is_a_failure(api: TestClient):
    main.run(CLAIM, "thread-1", stub(decide(CLAIM, "approve", 420.0), say("Done.")))
    stored = claim(api)
    assert stored["status"] == "waiting"
    assert "approved $420.00 but the payment was not made" in stored["failure"]
    assert stored["decision"] is None
    assert stored["payment"] is None


def test_a_failed_claim_can_be_run_again(api: TestClient):
    main.run(CLAIM, "thread-1", stub(say("Nothing to do.")))
    assert claim(api)["failure"]
    main.run(CLAIM, "thread-2", stub(decide(CLAIM, "decline", 0), say("Done.")))
    stored = claim(api)
    assert stored["status"] == "decided"
    assert stored["failure"] is None


def test_the_instructions_come_from_the_backend(api: TestClient):
    model = stub(decide(CLAIM, "decline", 0), say("Done."))
    main.run(CLAIM, "thread-1", model)
    system = model.seen[0][0]
    assert isinstance(system, SystemMessage)
    assert system.text == api.get("/api/instructions/claim").text


def test_the_agent_code_holds_no_instructions_and_reads_no_data():
    source = Path(main.__file__).read_text(encoding="utf-8")
    instructions = (
        Path(main.__file__).parents[1] / "backend" / "instructions" / "claim.md"
    )
    first_sentence = re.split(
        r"(?<=\.)\s", instructions.read_text(encoding="utf-8").split("\n\n")[1]
    )[0]
    assert first_sentence not in source
    assert "data/" not in source
    assert "policy_wording.md" not in source
    assert "open(" not in source
    assert "read_text" not in source


def test_get_claim_hides_earlier_steps_and_errors_come_back_as_text(api: TestClient):
    api.post(f"/api/claims/{CLAIM}/start")
    api.post(
        f"/api/claims/{CLAIM}/steps", json={"tool": "x", "input": "", "output": ""}
    )
    claim_text = main.get_claim.invoke({"claim_id": CLAIM})
    assert "steps" not in claim_text
    assert "Meridian Air" in claim_text
    assert main.get_claim.invoke({"claim_id": "CLM-0000"}).startswith("Error 404")
    assert main.get_policy.invoke({"policy_id": "POL-2001"}).startswith("{")
    assert main.get_customer.invoke({"customer_id": "CUS-3001"}).startswith("{")
    assert main.get_policy_wording.invoke({}).startswith("# UnderCover")
    refusal = main.pay_claim.invoke({"claim_id": CLAIM, "amount": 5.0})
    assert refusal.startswith("Error 409")


def test_model_name(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_stub_model_is_a_stub_model():
    assert isinstance(stub(say("hi")), StubModel)
