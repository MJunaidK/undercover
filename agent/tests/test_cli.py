import pytest
from fastapi.testclient import TestClient

from agent import claim, queue_agent
from agent.__main__ import main as cli
from agent.tests.stubs import Decliner, call, say, stub, use


def use_decliner(monkeypatch: pytest.MonkeyPatch, broken_on: str = "") -> None:
    monkeypatch.setattr(
        claim, "model", lambda: Decliner(messages=iter(()), broken_on=broken_on)
    )


def statuses(api: TestClient) -> dict[str, str]:
    return {c["claim_id"]: c["status"] for c in api.get("/api/claims").json()}


def test_one_claim_is_worked(
    api: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    use_decliner(monkeypatch)
    assert cli(["CLM-1003"]) == 0
    assert capsys.readouterr().out.splitlines() == ["CLM-1003: decline, decided"]
    counts = list(statuses(api).values())
    assert counts.count("decided") == 1
    assert counts.count("waiting") == 24
    assert api.get("/api/runs/current").json() is None


def test_a_failed_claim_is_printed_with_where_it_went(
    api: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    use_decliner(monkeypatch, broken_on="CLM-1002")
    assert cli(["CLM-1002"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1002: failed (attempt 1), back in the queue: "
        "RuntimeError: model unavailable"
    ]
    stored = api.get("/api/claims/CLM-1002").json()
    assert stored["status"] == "waiting"
    assert stored["failure"] == "RuntimeError: model unavailable"


def test_a_claim_that_is_not_waiting_is_refused(
    api: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    use_decliner(monkeypatch)
    api.post("/api/claims/CLM-1001/start")
    assert cli(["CLM-1001"]) == 1
    assert cli(["CLM-0000"]) == 1
    out = capsys.readouterr().out
    assert "CLM-1001: not a waiting claim (in_progress)" in out
    assert "CLM-0000: not a waiting claim (unknown)" in out


def test_the_queue_is_run_with_the_cap_and_the_summary_is_printed(
    api: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    use_decliner(monkeypatch)
    queue = stub(
        use(call("list_waiting_claims")),
        use(call("work_claim", claim_id="CLM-1001")),
        use(call("work_claim", claim_id="CLM-1002")),
        use(call("finish_run", summary="Two claims declined.")),
        say("Finished."),
    )
    monkeypatch.setattr(queue_agent, "model", lambda: queue)
    assert cli(["--cap", "2"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001: decline, decided",
        "CLM-1002: decline, decided",
        "",
        "Summary",
        "Two claims declined.",
    ]
    assert api.get("/api/runs/current").json()["cap"] == 2


def test_the_cap_is_the_number_of_waiting_claims_unless_it_is_lower(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
):
    caps: list[int] = []
    monkeypatch.setattr(
        "agent.__main__.run_queue", lambda cap: caps.append(cap) or "A summary."
    )
    api.post("/api/claims/CLM-1001/start")
    cli([])
    cli(["--cap", "5"])
    cli(["--cap", "100"])
    assert caps == [24, 5, 24]


@pytest.mark.parametrize(
    "argv", [["--cap", "0"], ["--cap", "five"], ["CLM-1001", "--cap", "2"]]
)
def test_bad_arguments_exit_with_an_error_and_start_nothing(
    api: TestClient, argv: list[str], capsys: pytest.CaptureFixture[str]
):
    with pytest.raises(SystemExit) as stopped:
        cli(argv)
    assert stopped.value.code == 2
    assert capsys.readouterr().err
    assert api.get("/api/runs/current").json() is None
    assert set(statuses(api).values()) == {"waiting"}


def test_with_no_waiting_claims_it_says_so_and_starts_no_run(
    api: TestClient, capsys: pytest.CaptureFixture[str]
):
    for claim_id in statuses(api):
        api.post(f"/api/claims/{claim_id}/start")
    assert cli([]) == 0
    assert capsys.readouterr().out == "No waiting claims.\n"
    assert api.get("/api/runs/current").json() is None


def test_a_named_claim_has_its_own_thread_id(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
):
    threads: list[str] = []
    monkeypatch.setattr(
        "agent.__main__.run",
        lambda claim_id, thread_id: threads.append(thread_id) or "ok",
    )
    cli(["CLM-1001"])
    cli(["CLM-1002"])
    assert threads[0].startswith("CLM-1001-")
    assert threads[1].startswith("CLM-1002-")
    assert len(set(threads)) == 2
