import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import seed
from backend.db import database_path, init_db
from backend.main import app

SOURCE_DIRS = [Path(__file__).parents[1], Path(__file__).parents[2] / "agent"]
# Built from two halves so a search for the folder name finds no code.
ANSWER_KEY = "ev" + "als"


def test_seed_never_overwrites_existing_rows(client: TestClient):
    with sqlite3.connect(database_path()) as db:
        db.execute("UPDATE claims SET status = 'decided' WHERE claim_id = 'CLM-1001'")
    init_db()
    assert client.get("/api/claims/CLM-1001").json()["status"] == "decided"


def test_restart_keeps_claim_status(client: TestClient):
    with sqlite3.connect(database_path()) as db:
        db.execute(
            "UPDATE claims SET status = 'in_progress' WHERE claim_id = 'CLM-1002'"
        )
    with TestClient(app):
        pass
    statuses = {
        claim["claim_id"]: claim["status"] for claim in client.get("/api/claims").json()
    }
    assert statuses["CLM-1002"] == "in_progress"
    assert len(statuses) == 25


def test_reseeding_resets_claims_steps_and_runs(
    client: TestClient, capsys: pytest.CaptureFixture[str]
):
    client.post("/api/claims/CLM-1001/start")
    client.post(
        "/api/claims/CLM-1001/steps",
        json={"tool": "get_claim", "input": "{}", "output": "{}"},
    )
    client.post("/api/claims/CLM-1001/failure", json={"message": "x"})
    client.post("/api/runs", json={"cap": 5})
    seed.main()
    claims = client.get("/api/claims").json()
    assert len(claims) == 25
    assert {c["status"] for c in claims} == {"waiting"}
    assert {c["failed_attempts"] for c in claims} == {0}
    assert client.get("/api/claims/CLM-1001").json()["steps"] == []
    assert client.get("/api/runs/current").json() is None
    assert str(database_path()) in capsys.readouterr().out


def test_no_code_reads_the_answer_key():
    sources = [
        path
        for folder in SOURCE_DIRS
        for path in folder.rglob("*")
        if path.suffix in {".py", ".md"} and "tests" not in path.parts
    ]
    assert sources
    for path in sources:
        assert ANSWER_KEY not in path.read_text(encoding="utf-8").lower(), path
