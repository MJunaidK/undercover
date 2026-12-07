from typing import Any

import pytest
from fastapi.testclient import TestClient

TODOS = [
    {"task": "Work CLM-1001", "status": "in_progress"},
    {"task": "Work CLM-1002", "status": "todo"},
]


def start_run(client: TestClient, cap: int = 5) -> dict[str, Any]:
    return client.post("/api/runs", json={"cap": cap}).json()


def test_start_run_returns_an_open_run_with_no_todos(client: TestClient):
    response = client.post("/api/runs", json={"cap": 5})
    assert response.status_code == 200
    run = response.json()
    assert run["cap"] == 5
    assert run["todos"] == []
    assert run["started_at"]
    assert run["finished_at"] is None
    assert run["summary"] is None


@pytest.mark.parametrize("body", [{"cap": 0}, {}, {"cap": "five"}, {"cap": -1}])
def test_start_run_needs_a_cap_of_at_least_one(client: TestClient, body: object):
    assert client.post("/api/runs", json=body).status_code == 422


def test_there_is_no_current_run_until_one_starts(client: TestClient):
    response = client.get("/api/runs/current")
    assert response.status_code == 200
    assert response.json() is None


def test_the_current_run_is_the_latest(client: TestClient):
    first = start_run(client, 3)
    second = start_run(client, 7)
    assert second["run_id"] > first["run_id"]
    assert client.get("/api/runs/current").json()["cap"] == 7


def test_update_todos_stores_the_list_in_order_and_replaces_it(client: TestClient):
    run = start_run(client)
    path = f"/api/runs/{run['run_id']}/todos"
    assert client.put(path, json={"todos": TODOS}).json()["todos"] == TODOS
    later = [{"task": "Work CLM-1001", "status": "done"}]
    client.put(path, json={"todos": later})
    assert client.get("/api/runs/current").json()["todos"] == later


def test_update_todos_checks_the_status_and_the_run(client: TestClient):
    run = start_run(client)
    bad = {"todos": [{"task": "Work CLM-1001", "status": "finished"}]}
    assert client.put(f"/api/runs/{run['run_id']}/todos", json=bad).status_code == 422
    assert client.put("/api/runs/99/todos", json={"todos": TODOS}).status_code == 404


def test_every_todo_status_is_accepted(client: TestClient):
    run = start_run(client)
    statuses = ["todo", "in_progress", "done", "left_for_handler"]
    todos = [{"task": f"Task {n}", "status": s} for n, s in enumerate(statuses)]
    response = client.put(f"/api/runs/{run['run_id']}/todos", json={"todos": todos})
    assert response.status_code == 200
    assert response.json()["todos"] == todos


def test_finish_run_stores_the_summary_and_the_time_once(client: TestClient):
    run = start_run(client)
    path = f"/api/runs/{run['run_id']}/finish"
    response = client.post(path, json={"summary": "Five claims worked."})
    assert response.status_code == 200
    finished = client.get("/api/runs/current").json()
    assert finished["summary"] == "Five claims worked."
    assert finished["finished_at"]
    assert client.post(path, json={"summary": "Again"}).status_code == 409
    assert client.get("/api/runs/current").json()["summary"] == "Five claims worked."


def test_finish_run_needs_a_summary_and_a_known_run(client: TestClient):
    run = start_run(client)
    assert (
        client.post(
            f"/api/runs/{run['run_id']}/finish", json={"summary": ""}
        ).status_code
        == 422
    )
    assert client.post("/api/runs/99/finish", json={"summary": "x"}).status_code == 404
