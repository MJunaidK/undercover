import pytest
from fastapi.testclient import TestClient

from agent import claim
from agent.__main__ import main as cli
from agent.tests.stubs import Decliner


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


def test_every_waiting_claim_is_worked_in_order_and_others_are_skipped(
    api: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    use_decliner(monkeypatch)
    api.post("/api/claims/CLM-1002/start")
    api.post("/api/claims/CLM-1004/start")
    assert cli([]) == 0
    lines = capsys.readouterr().out.splitlines()
    ids = [line.split(":")[0] for line in lines]
    assert len(lines) == 23
    assert ids == sorted(ids)
    assert "CLM-1002" not in ids
    assert "CLM-1004" not in ids
    assert all(line.endswith("decline, decided") for line in lines)
    assert statuses(api)["CLM-1002"] == "in_progress"


def test_a_failed_claim_is_printed_and_the_next_claim_is_worked(
    api: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    use_decliner(monkeypatch, broken_on="CLM-1002")
    assert cli([]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[1] == (
        "CLM-1002: failed (attempt 1), back in the queue: "
        "RuntimeError: model unavailable"
    )
    assert lines[2] == "CLM-1003: decline, decided"
    claim = api.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "waiting"
    assert claim["failure"] == "RuntimeError: model unavailable"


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


def test_each_run_has_its_own_thread_id(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
):
    threads: list[str] = []
    monkeypatch.setattr(
        "agent.__main__.run",
        lambda claim_id, thread_id: threads.append(thread_id) or "ok",
    )
    api.post("/api/claims/CLM-1001/start")
    cli([])
    cli([])
    assert len(threads) == 48
    assert len(set(threads)) == 48
    assert threads[0].startswith("CLM-1002-")
