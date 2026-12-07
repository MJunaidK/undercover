import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import SystemMessage

from agent import api as agent_api
from agent import claim as claim_agent
from agent import model
from agent.tests.stubs import (
    BrokenModel,
    Flaky,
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
    use(call("read_section", document="policy_wording", section="3")),
]
FORBIDDEN = {
    "sign_off_claim",
    "start_claim",
    "add_step",
    "fail_claim",
    "get_policy_wording",
}


def stored_claim(api: TestClient, claim_id: str = CLAIM) -> dict[str, Any]:
    return api.get(f"/api/claims/{claim_id}").json()


def test_the_claim_agent_has_exactly_eight_tools():
    names = {tool.name for tool in claim_agent.TOOLS}
    assert names == {
        "get_claim",
        "get_policy",
        "get_customer",
        "list_sections",
        "search_documents",
        "read_section",
        "decide_claim",
        "pay_claim",
    }
    assert len(claim_agent.TOOLS) == 8
    assert not names & FORBIDDEN


def test_approval_within_the_limit_is_paid_and_decided(api: TestClient):
    model_ = stub(
        *READS,
        decide(CLAIM, "approve", 420.0),
        use(call("pay_claim", claim_id=CLAIM, amount=420.0)),
        say("Done."),
    )
    result = claim_agent.run(CLAIM, "thread-1", model_)
    stored = stored_claim(api)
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
        "read_section",
        "decide_claim",
        "pay_claim",
    ]
    assert result == "CLM-1001: approve $420.00, decided"


def test_a_claim_is_worked_by_looking_up_sections(api: TestClient):
    model_ = stub(
        use(call("list_sections", document="claims_manual")),
        use(call("search_documents", query="third claim in 12 months")),
        use(call("read_section", document="claims_manual", section="9")),
        use(call("read_section", document="policy_wording", section="10")),
        decide(CLAIM, "decline", 0),
        say("Done."),
    )
    claim_agent.run(CLAIM, "thread-1", model_)
    steps = stored_claim(api)["steps"]
    assert json.loads(steps[2]["input"]) == {
        "document": "claims_manual",
        "section": "9",
    }
    assert steps[2]["output"].startswith("Claims manual, section 9: Repeat claims\n\n")
    assert "third claim" in steps[2]["output"]
    assert steps[3]["output"].startswith(
        "Policy wording, section 10: How we work out your payment"
    )
    assert "[claims_manual 14] Records" in steps[0]["output"]
    assert "[claims_manual 9] Repeat claims:" in steps[1]["output"]


def test_lookup_tools_report_what_they_cannot_find(api: TestClient):
    nothing = claim_agent.search_documents.invoke({"query": "xyzzy"})
    assert nothing.startswith("No section matches")
    missing = claim_agent.read_section.invoke(
        {"document": "claims_manual", "section": "99"}
    )
    assert missing.startswith("Error 404")
    sections = claim_agent.list_sections.invoke({"document": "policy_wording"})
    assert sections.splitlines()[0] == "[policy_wording 1] Your plan"
    assert len(sections.splitlines()) == 12


def test_steps_hold_each_tool_call_and_its_result(api: TestClient):
    claim_agent.run(
        CLAIM, "thread-1", stub(*READS, decide(CLAIM, "decline", 0), say("Done."))
    )
    steps = stored_claim(api)["steps"]
    assert '"policy_id": "POL-2001"' in steps[1]["input"]
    assert '"plan"' in steps[1]["output"]
    assert "Trip Delay" in steps[3]["output"]
    assert steps[4]["tool"] == "decide_claim"
    assert all(step["at"] for step in steps)


def test_an_over_limit_payment_is_blocked_and_the_run_still_finishes(api: TestClient):
    model_ = stub(
        decide(CLAIM, "approve", 1250.0),
        use(call("pay_claim", claim_id=CLAIM, amount=1250.0)),
        say("Waiting for sign-off."),
    )
    result = claim_agent.run(CLAIM, "thread-1", model_)
    stored = stored_claim(api)
    assert stored["status"] == "awaiting_signoff"
    assert stored["payment"] is None
    assert stored["failure"] is None
    assert "Error 409" in stored["steps"][-1]["output"]
    assert result == "CLM-1001: approve $1,250.00, awaiting_signoff"


def test_an_over_limit_approval_that_is_not_paid_is_not_a_failure(api: TestClient):
    claim_agent.run(
        CLAIM, "thread-1", stub(decide(CLAIM, "approve", 1250.0), say("Done."))
    )
    stored = stored_claim(api)
    assert stored["status"] == "awaiting_signoff"
    assert stored["failure"] is None


def test_a_run_that_never_stops_ends_at_the_step_limit(api: TestClient):
    result = claim_agent.run(CLAIM, "thread-1", forever())
    stored = stored_claim(api)
    assert stored["status"] == "waiting"
    assert f"limit of {claim_agent.STEP_LIMIT} steps" in stored["failure"]
    assert len(stored["steps"]) > 5
    assert "failed" in result


def test_a_model_that_always_fails_leaves_the_real_error_as_the_failure(
    api: TestClient,
):
    result = claim_agent.run(CLAIM, "thread-1", BrokenModel(messages=iter(())))
    stored = stored_claim(api)
    assert stored["status"] == "waiting"
    assert stored["failure"] == "RuntimeError: model unavailable"
    assert (
        result == "CLM-1001: failed (attempt 1), back in the queue: "
        "RuntimeError: model unavailable"
    )


def test_a_model_that_fails_once_is_retried_and_the_claim_is_decided(api: TestClient):
    replies = iter([decide(CLAIM, "decline", 0), say("Done.")])
    result = claim_agent.run(CLAIM, "thread-1", Flaky(messages=replies, failures=1))
    stored = stored_claim(api)
    assert stored["status"] == "decided"
    assert stored["failure"] is None
    assert result == "CLM-1001: decline, decided"


class FlakyBackend:
    """Wraps the test client and times out the first calls to one path."""

    def __init__(self, client: TestClient, path: str, failures: int):
        self.client = client
        self.path = path
        self.failures = failures

    def request(self, method: str, url: str, **kwargs: Any) -> Any:
        if url == self.path and self.failures > 0:
            self.failures -= 1
            raise httpx.ConnectTimeout("timed out")
        return self.client.request(method, url, **kwargs)


def test_a_backend_call_that_times_out_once_is_retried_and_recorded_once(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
):
    flaky = FlakyBackend(api, "/api/policies/POL-2001", failures=1)
    monkeypatch.setattr(agent_api, "backend", lambda: flaky)
    model_ = stub(
        use(call("get_policy", policy_id="POL-2001")),
        decide(CLAIM, "decline", 0),
        say("Done."),
    )
    claim_agent.run(CLAIM, "thread-1", model_)
    steps = stored_claim(api)["steps"]
    assert [step["tool"] for step in steps] == ["get_policy", "decide_claim"]
    assert steps[0]["output"].startswith("{")
    assert flaky.failures == 0


def test_a_backend_call_that_keeps_failing_goes_back_to_the_model_as_an_error(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
):
    flaky = FlakyBackend(api, "/api/policies/POL-2001", model.MAX_RETRIES + 1)
    monkeypatch.setattr(agent_api, "backend", lambda: flaky)
    model_ = stub(
        use(call("get_policy", policy_id="POL-2001")),
        decide(CLAIM, "refer", 0),
        say("Done."),
    )
    claim_agent.run(CLAIM, "thread-1", model_)
    steps = stored_claim(api)["steps"]
    assert steps[0]["output"] == "Error ConnectTimeout: timed out"
    assert stored_claim(api)["status"] == "decided"


def test_a_run_that_records_no_decision_is_a_failure(api: TestClient):
    claim_agent.run(
        CLAIM,
        "thread-1",
        stub(use(call("get_claim", claim_id=CLAIM)), say("I am done.")),
    )
    stored = stored_claim(api)
    assert stored["status"] == "waiting"
    assert stored["failure"] == "The agent ended without recording a decision"
    assert len(stored["steps"]) == 1


def test_an_approval_that_is_not_paid_is_a_failure(api: TestClient):
    claim_agent.run(
        CLAIM, "thread-1", stub(decide(CLAIM, "approve", 420.0), say("Done."))
    )
    stored = stored_claim(api)
    assert stored["status"] == "waiting"
    assert "approved $420.00 but the payment was not made" in stored["failure"]
    assert stored["decision"] is None
    assert stored["payment"] is None


def test_a_failed_claim_can_be_run_again(api: TestClient):
    claim_agent.run(CLAIM, "thread-1", stub(say("Nothing to do.")))
    assert stored_claim(api)["failure"]
    claim_agent.run(CLAIM, "thread-2", stub(decide(CLAIM, "decline", 0), say("Done.")))
    stored = stored_claim(api)
    assert stored["status"] == "decided"
    assert stored["failure"] is None


def test_the_first_failure_says_back_in_the_queue_and_the_second_leaves_it(
    api: TestClient,
):
    first = claim_agent.run(CLAIM, "thread-1", stub(say("Nothing to do.")))
    assert first == (
        "CLM-1001: failed (attempt 1), back in the queue: "
        "The agent ended without recording a decision"
    )
    second = claim_agent.run(CLAIM, "thread-2", stub(say("Still nothing.")))
    assert second == (
        "CLM-1001: failed (attempt 2), left for a handler: "
        "The agent ended without recording a decision"
    )
    assert stored_claim(api)["status"] == "left_for_handler"


def test_a_claim_cannot_be_decided_twice(api: TestClient):
    model_ = stub(
        decide(CLAIM, "decline", 0),
        decide(CLAIM, "approve", 100.0),
        say("Done."),
    )
    claim_agent.run(CLAIM, "thread-1", model_)
    stored = stored_claim(api)
    assert stored["decision"]["outcome"] == "decline"
    assert stored["steps"][1]["output"].startswith("Error 409")


def test_a_claim_that_is_not_waiting_is_not_started_or_failed(api: TestClient):
    api.post(f"/api/claims/{CLAIM}/start")
    result = claim_agent.run(CLAIM, "thread-1", stub(say("Done.")))
    assert result.startswith("CLM-1001: not started, Error 409")
    stored = stored_claim(api)
    assert stored["status"] == "in_progress"
    assert stored["failure"] is None
    assert stored["failed_attempts"] == 0


def test_the_instructions_come_from_the_backend(api: TestClient):
    model_ = stub(decide(CLAIM, "decline", 0), say("Done."))
    claim_agent.run(CLAIM, "thread-1", model_)
    system = model_.seen[0][0]
    assert isinstance(system, SystemMessage)
    assert system.text == api.get("/api/instructions/claim").text


def test_the_agent_code_holds_no_instructions_and_reads_no_data():
    agent_dir = Path(claim_agent.__file__).parent
    instructions = agent_dir.parent / "backend" / "instructions"
    first_sentences = [
        re.split(
            r"(?<=\.)\s",
            (instructions / f"{name}.md").read_text(encoding="utf-8").split("\n\n")[1],
        )[0]
        for name in ("claim", "queue")
    ]
    sources = list(agent_dir.glob("*.py"))
    assert sources
    for source in sources:
        code = source.read_text(encoding="utf-8")
        assert not any(sentence in code for sentence in first_sentences), source
        assert "data/" not in code, source
        assert "policy_wording.md" not in code, source
        assert "open(" not in code, source
        assert "read_text" not in code, source


def test_get_claim_hides_earlier_steps_and_errors_come_back_as_text(api: TestClient):
    api.post(f"/api/claims/{CLAIM}/start")
    api.post(
        f"/api/claims/{CLAIM}/steps", json={"tool": "x", "input": "", "output": ""}
    )
    claim_text = claim_agent.get_claim.invoke({"claim_id": CLAIM})
    assert "steps" not in claim_text
    assert "Meridian Air" in claim_text
    missing = claim_agent.get_claim.invoke({"claim_id": "CLM-0000"})
    assert missing.startswith("Error 404")
    assert claim_agent.get_policy.invoke({"policy_id": "POL-2001"}).startswith("{")
    assert claim_agent.get_customer.invoke({"customer_id": "CUS-3001"}).startswith("{")
    refusal = claim_agent.pay_claim.invoke({"claim_id": CLAIM, "amount": 5.0})
    assert refusal.startswith("Error 409")


def test_model_name(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    default = model.model()
    assert default.model_name == "deepseek/deepseek-v4.1-flash"
    assert default.reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    override = model.model()
    assert override.model_name == "openrouter/free"
    assert override.reasoning_effort is None


def test_stub_model_is_a_stub_model():
    assert isinstance(stub(say("hi")), StubModel)
