from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

from agent import queue_agent
from agent.queue_agent import QueueRun, queue_tools
from agent.tests.stubs import (
    BrokenModel,
    Decliner,
    StubModel,
    call,
    forever,
    say,
    stub,
    use,
)

LIST = use(call("list_waiting_claims"))
CLAIM_TOOLS = {
    "get_claim",
    "get_policy",
    "get_customer",
    "list_sections",
    "search_documents",
    "read_section",
    "decide_claim",
    "pay_claim",
}
FORBIDDEN = {"sign_off_claim", "start_claim", "add_step", "fail_claim"}


def todos(*items: tuple[str, str]) -> AIMessage:
    return use(call("write_todos", todos=[{"task": t, "status": s} for t, s in items]))


def work(claim_id: str) -> AIMessage:
    return use(call("work_claim", claim_id=claim_id))


def finish(summary: str = "The queue is worked.") -> AIMessage:
    return use(call("finish_run", summary=summary))


def decliner(**fields: Any) -> Decliner:
    return Decliner(messages=iter(()), **fields)


def queue_stub(*replies: AIMessage) -> StubModel:
    return stub(*replies, say("Finished."))


def statuses(api: TestClient) -> dict[str, str]:
    return {c["claim_id"]: c["status"] for c in api.get("/api/claims").json()}


def current_run(api: TestClient) -> dict[str, Any]:
    return api.get("/api/runs/current").json()


def tool_texts(model: StubModel) -> list[str]:
    """Return what every tool said to the queue agent, in order."""
    return [m.text for m in model.seen[-1] if isinstance(m, ToolMessage)]


def test_the_queue_agent_has_exactly_four_tools():
    names = {tool.name for tool in queue_tools(QueueRun(1, 5))}
    assert names == {"list_waiting_claims", "write_todos", "work_claim", "finish_run"}
    assert not names & CLAIM_TOOLS
    assert not names & FORBIDDEN


def test_a_run_works_claims_stores_its_todo_list_and_finishes_with_a_summary(
    api: TestClient, capsys: pytest.CaptureFixture[str]
):
    final = [("Work CLM-1001", "done"), ("Work CLM-1002", "done")]
    final += [("Work CLM-1003", "done"), ("Write the summary", "done")]
    queue = queue_stub(
        LIST,
        todos(
            ("Work CLM-1001", "in_progress"),
            ("Work CLM-1002", "todo"),
            ("Work CLM-1003", "todo"),
            ("Write the summary", "todo"),
        ),
        work("CLM-1001"),
        todos(*final[:1], ("Work CLM-1002", "in_progress"), ("Work CLM-1003", "todo")),
        work("CLM-1002"),
        work("CLM-1003"),
        todos(*final),
        finish("Three claims worked, all declined."),
    )
    summary = queue_agent.run_queue(3, queue, decliner())
    run = current_run(api)
    assert summary == "Three claims worked, all declined."
    assert run["cap"] == 3
    assert run["todos"] == [{"task": t, "status": s} for t, s in final]
    assert run["finished_at"]
    assert run["summary"] == summary
    found = statuses(api)
    assert [found[f"CLM-100{n}"] for n in (1, 2, 3)] == ["decided"] * 3
    assert list(found.values()).count("waiting") == 22
    out = capsys.readouterr().out.splitlines()
    assert out == [f"CLM-100{n}: decline, decided" for n in (1, 2, 3)]


def test_each_claim_agent_starts_clean_and_the_queue_agent_never_sees_a_claim(
    api: TestClient,
):
    claim_llm = decliner()
    queue = queue_stub(
        LIST, work("CLM-1001"), work("CLM-1002"), work("CLM-1003"), finish()
    )
    queue_agent.run_queue(3, queue, claim_llm)
    firsts = [messages for messages in claim_llm.seen if len(messages) == 2]
    assert len(firsts) == 3
    for messages, number in zip(firsts, (1, 2, 3), strict=True):
        assert isinstance(messages[0], SystemMessage)
        assert messages[1].text == f"Work claim CLM-100{number}."
    everything = " ".join(m.text for sent in queue.seen for m in sent)
    assert "Meridian Air" not in everything
    assert "Flight home canceled by the airline" in everything


def test_the_run_stops_at_its_cap_and_leaves_the_rest_waiting(api: TestClient):
    queue = queue_stub(
        LIST, work("CLM-1001"), work("CLM-1002"), work("CLM-1003"), finish()
    )
    queue_agent.run_queue(2, queue, decliner())
    found = statuses(api)
    assert [found[f"CLM-100{n}"] for n in (1, 2)] == ["decided", "decided"]
    assert list(found.values()).count("waiting") == 23
    assert "cap of 2 claims is reached" in tool_texts(queue)[3]
    assert api.get("/api/claims/CLM-1003").json()["steps"] == []
    assert current_run(api)["finished_at"]


def test_a_failed_claim_does_not_stop_the_run_and_a_second_failure_leaves_it(
    api: TestClient,
):
    queue = queue_stub(
        LIST,
        work("CLM-1001"),
        work("CLM-1002"),
        work("CLM-1003"),
        work("CLM-1002"),
        work("CLM-1002"),
        finish("Two decided, one left for a handler."),
    )
    queue_agent.run_queue(3, queue, decliner(broken_on="CLM-1002"))
    found = statuses(api)
    assert found["CLM-1001"] == found["CLM-1003"] == "decided"
    assert found["CLM-1002"] == "left_for_handler"
    claim = api.get("/api/claims/CLM-1002").json()
    assert claim["failed_attempts"] == 2
    assert claim["failure"] == "RuntimeError: model unavailable"
    texts = tool_texts(queue)
    assert texts[2] == (
        "CLM-1002: failed (attempt 1), back in the queue: "
        "RuntimeError: model unavailable"
    )
    assert texts[3] == "CLM-1003: decline, decided"
    assert texts[4].startswith("CLM-1002: failed (attempt 2), left for a handler")
    assert texts[5] == "CLM-1002: not started, it is left_for_handler, not waiting"
    assert current_run(api)["summary"] == "Two decided, one left for a handler."


def test_a_failed_claim_is_tried_again_without_using_the_cap(api: TestClient):
    queue = queue_stub(
        LIST,
        work("CLM-1001"),
        work("CLM-1002"),
        work("CLM-1003"),
        work("CLM-1002"),
        finish(),
    )
    queue_agent.run_queue(3, queue, decliner(broken_on="CLM-1002", breaks=3))
    claim = api.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "decided"
    assert claim["failed_attempts"] == 1
    assert claim["failure"] is None
    assert [s["tool"] for s in claim["steps"]] == [
        "get_claim",
        "get_claim",
        "decide_claim",
    ]
    assert tool_texts(queue)[4] == "CLM-1002: decline, decided"


def test_finish_run_refuses_while_a_waiting_claim_is_within_the_cap(api: TestClient):
    queue = queue_stub(
        LIST,
        work("CLM-1001"),
        work("CLM-1002"),
        finish("Too soon."),
        work("CLM-1003"),
        finish("All three."),
    )
    queue_agent.run_queue(3, queue, decliner())
    refusal = tool_texts(queue)[3]
    assert refusal.startswith("Error: not finished")
    assert "CLM-1003" in refusal
    assert current_run(api)["summary"] == "All three."


def test_finish_run_names_a_few_claims_and_counts_the_rest(api: TestClient):
    run = api.post("/api/runs", json={"cap": 10}).json()
    finish_run = {t.name: t for t in queue_tools(QueueRun(run["run_id"], 10))}[
        "finish_run"
    ]
    refusal = finish_run.invoke({"summary": "Done."})
    assert "CLM-1001, CLM-1002, CLM-1003, CLM-1004, CLM-1005 and 20 more" in refusal
    assert current_run(api)["finished_at"] is None


def test_finish_run_accepts_claims_beyond_the_cap_and_claims_left_for_a_handler(
    api: TestClient,
):
    run = api.post("/api/runs", json={"cap": 2}).json()
    queue = QueueRun(run["run_id"], 2, worked={"CLM-1001", "CLM-1002"})
    finish_run = {t.name: t for t in queue_tools(queue)}["finish_run"]
    api.post("/api/claims/CLM-1001/start")
    api.post(
        "/api/claims/CLM-1001/decision",
        json={"outcome": "decline", "payout": 0, "reason": "x", "policy_section": "y"},
    )
    for _ in range(2):
        api.post("/api/claims/CLM-1002/start")
        api.post("/api/claims/CLM-1002/failure", json={"message": "broke"})
    assert finish_run.invoke({"summary": "Two worked."}) == "The run is finished."
    assert current_run(api)["summary"] == "Two worked."
    assert "already finished" in finish_run.invoke({"summary": "Again."})


def test_write_todos_reports_a_list_the_backend_refuses(api: TestClient):
    run = api.post("/api/runs", json={"cap": 2}).json()
    write = {t.name: t for t in queue_tools(QueueRun(run["run_id"], 2))}["write_todos"]
    assert write.invoke({"todos": [{"task": "Work", "status": "done"}]}).endswith(
        "updated."
    )
    assert current_run(api)["todos"] == [{"task": "Work", "status": "done"}]


def test_list_waiting_claims_shows_each_claim_briefly_and_what_is_left(
    api: TestClient,
):
    run = api.post("/api/runs", json={"cap": 2}).json()
    queue = QueueRun(run["run_id"], 2, worked={"CLM-1001"})
    api.post("/api/claims/CLM-1001/start")
    listing = {t.name: t for t in queue_tools(queue)}["list_waiting_claims"]
    text = listing.invoke({})
    assert '"cap": 2' in text
    assert '"worked_so_far": ["CLM-1001"]' in text
    assert '"claim_id": "CLM-1002"' in text
    assert '"claim_id": "CLM-1001"' not in text.split('"waiting"')[1]
    assert "Meridian" not in text


def test_a_run_the_agent_does_not_finish_is_closed_with_the_reason(
    api: TestClient,
):
    queue = stub(LIST, work("CLM-1001"), say("I am done."))
    summary = queue_agent.run_queue(3, queue, decliner())
    assert summary == (
        "The run ended early: the agent stopped without finishing it. "
        "It worked 1 of 3 claims, and 24 claims are still waiting."
    )
    assert current_run(api)["finished_at"]
    assert "in_progress" not in statuses(api).values()


def test_a_queue_agent_that_fails_ends_the_run_and_leaves_no_claim_in_progress(
    api: TestClient,
):
    summary = queue_agent.run_queue(3, BrokenModel(messages=iter(())), decliner())
    assert summary.startswith("The run ended early: RuntimeError: model unavailable")
    assert current_run(api)["finished_at"]
    assert set(statuses(api).values()) == {"waiting"}


def test_a_queue_agent_that_never_stops_ends_at_its_step_limit(api: TestClient):
    summary = queue_agent.run_queue(1, forever(), decliner())
    assert "limit of 18 steps" in summary
    assert current_run(api)["finished_at"]


def test_the_queue_instructions_come_from_the_backend(api: TestClient):
    queue = queue_stub(LIST, finish("Nothing to do."))
    queue_agent.run_queue(1, queue, decliner())
    system = queue.seen[0][0]
    assert isinstance(system, SystemMessage)
    assert system.text == api.get("/api/instructions/queue").text


def test_each_claim_run_has_its_own_thread_id(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
):
    threads: list[str] = []

    def fake_run(claim_id: str, thread_id: str, _llm: Any) -> str:
        threads.append(thread_id)
        return f"{claim_id}: decline, decided"

    monkeypatch.setattr(queue_agent, "run", fake_run)
    queue = queue_stub(LIST, work("CLM-1001"), work("CLM-1002"), finish())
    queue_agent.run_queue(2, queue, decliner())
    assert len(set(threads)) == 2
    assert threads[0].startswith("CLM-1001-")
