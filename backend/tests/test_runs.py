from typing import Any

from fastapi.testclient import TestClient

from backend import seed
from backend.main import app

client = TestClient(app, base_url="http://testserver/api/v1")

TODOS = [
    {"content": "Work CLM-1001", "status": "done"},
    {"content": "Work CLM-1002", "status": "in_progress"},
    {"content": "Check for missed claims", "status": "pending"},
]


def status(claim_id: str) -> str:
    return client.get(f"/claims/{claim_id}").json()["status"]


def fail(claim_id: str) -> dict[str, Any]:
    client.post(f"/claims/{claim_id}/start")
    return client.post(f"/claims/{claim_id}/release").json()


def test_a_first_failure_puts_the_claim_back():
    assert fail("CLM-1001")["status"] == "waiting"
    assert client.post("/claims/CLM-1001/start").json()["status"] == "in_progress"


def test_a_second_failure_leaves_the_claim_for_a_handler():
    fail("CLM-1001")
    assert fail("CLM-1001")["status"] == "needs_handler"
    refused = client.post("/claims/CLM-1001/start")
    assert refused.status_code == 409
    assert refused.json()["detail"] == (
        "CLM-1001 is left for a handler; to start it must be in progress or waiting"
    )
    summary = next(
        c for c in client.get("/claims").json() if c["claim_id"] == "CLM-1001"
    )
    assert summary["status"] == "needs_handler"


def test_only_a_claim_in_progress_can_be_released():
    waiting = client.post("/claims/CLM-1001/release")
    assert waiting.status_code == 409
    assert waiting.json()["detail"] == (
        "CLM-1001 is waiting; to release it must be in progress"
    )
    assert client.post("/claims/CLM-9999/release").status_code == 404


def test_an_error_is_recorded_as_a_step():
    step = {"thread_id": "t", "kind": "error", "name": "", "content": "Timed out"}
    assert client.post("/claims/CLM-1001/steps", json=step).status_code == 200
    assert client.get("/claims/CLM-1001/steps").json()[0]["kind"] == "error"


def test_there_is_no_run_at_first():
    assert client.get("/runs/latest").json() is None


def test_a_run_keeps_its_latest_to_do_list():
    run = client.post("/runs", json={"cap": 5}).json()
    assert run["status"] == "running"
    assert run["cap"] == 5
    assert run["todos"] == []
    path = f"/runs/{run['run_id']}/todos"
    client.post(path, json={"todos": [{"content": "Plan", "status": "pending"}]})
    assert client.post(path, json={"todos": TODOS}).json()["todos"] == TODOS
    assert client.get("/runs/latest").json()["todos"] == TODOS


def test_a_to_do_needs_a_known_status():
    run = client.post("/runs", json={"cap": 5}).json()
    maybe = {"todos": [{"content": "Work CLM-1001", "status": "maybe"}]}
    assert client.post(f"/runs/{run['run_id']}/todos", json=maybe).status_code == 422
    assert client.post("/runs", json={"cap": 0}).status_code == 422
    assert client.post("/runs/99/todos", json={"todos": []}).status_code == 404


def test_a_run_finishes_once():
    run = client.post("/runs", json={"cap": 5}).json()
    path = f"/runs/{run['run_id']}/finish"
    finished = client.post(path, json={"summary": "Five claims decided."}).json()
    assert finished["status"] == "finished"
    assert finished["summary"] == "Five claims decided."
    assert finished["finished_at"]
    again = client.post(path, json={"summary": "Again."})
    assert again.status_code == 409
    assert again.json()["detail"] == f"Run {run['run_id']} has already finished"


def test_the_latest_run_is_the_newest():
    client.post("/runs", json={"cap": 5})
    newest = client.post("/runs", json={"cap": 2}).json()
    assert client.get("/runs/latest").json()["run_id"] == newest["run_id"]


def test_a_new_run_clears_up_after_one_that_never_finished():
    old = client.post("/runs", json={"cap": 5}).json()
    client.post("/claims/CLM-1001/start")
    client.post("/runs", json={"cap": 5})
    assert status("CLM-1001") == "waiting"
    stopped = client.post(f"/runs/{old['run_id']}/finish", json={"summary": "Late."})
    assert stopped.status_code == 409
    fail("CLM-1001")
    assert status("CLM-1001") == "waiting"


def test_a_new_run_leaves_claims_alone_when_no_run_was_left_open():
    client.post("/claims/CLM-1001/start")
    client.post("/runs", json={"cap": 5})
    assert status("CLM-1001") == "in_progress"


def test_seed_resets_failures_and_runs():
    fail("CLM-1001")
    client.post("/runs", json={"cap": 5})
    seed.seed()
    assert client.get("/runs/latest").json() is None
    fail("CLM-1001")
    assert status("CLM-1001") == "waiting"
