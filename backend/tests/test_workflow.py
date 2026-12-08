from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

from fastapi.testclient import TestClient

from backend import claims, db, seed
from backend.main import app

client = TestClient(app)

APPROVE_420 = {
    "outcome": "approve",
    "payout": 420.0,
    "reasons": "The flight was canceled for a crew problem. The costs are covered.",
    "policy_section": "Section 3, Trip Delay",
}
APPROVE_1250 = {
    **APPROVE_420,
    "payout": 1250.0,
    "policy_section": "Section 7, Emergency Medical",
}
DECLINE = {
    "outcome": "decline",
    "payout": 0.0,
    "reasons": "The belongings were left unattended.",
    "policy_section": "Section 5, Baggage and Personal Effects",
}


def post(path: str, body: dict[str, Any] | None = None):
    return client.post(f"/api/v1/claims/{path}", json=body)


def claim(claim_id: str) -> dict[str, Any]:
    return client.get(f"/api/v1/claims/{claim_id}").json()


def decide(claim_id: str, decision: dict[str, Any]) -> dict[str, Any]:
    post(f"{claim_id}/start")
    return post(f"{claim_id}/decision", decision).json()


def payments() -> int:
    with db.connect() as connection:
        return connection.execute("SELECT COUNT(*) FROM payments").fetchone()[0]


def test_start_claim():
    response = post("CLM-1001/start")
    assert response.json()["status"] == "in_progress"
    assert post("CLM-1001/start").json() == response.json()


def test_payment_over_the_limit_waits_for_sign_off():
    assert decide("CLM-1003", APPROVE_1250)["status"] == "waiting_for_sign_off"
    refused = post("CLM-1003/payment", {"amount": 1250.0})
    assert refused.status_code == 409
    assert refused.json()["detail"] == (
        "A payout over $1,000.00 waits for a handler's sign-off"
    )
    assert claim("CLM-1003")["payment"] is None

    signed = post("CLM-1003/sign-off", {"handler_id": "HND-01"}).json()
    assert signed["status"] == "decided"
    assert signed["payment"]["amount"] == 1250.0
    assert signed["payment"]["signed_off_by"] == "HND-01"

    again = post("CLM-1003/payment", {"amount": 1250.0})
    assert again.status_code == 200
    assert again.json() == signed["payment"]
    assert post("CLM-1003/sign-off", {"handler_id": "HND-01"}).json() == signed
    assert post("CLM-1003/sign-off", {"handler_id": "HND-02"}).status_code == 409
    assert payments() == 1


def test_payment_under_the_limit():
    assert decide("CLM-1001", APPROVE_420)["status"] == "decided"
    wrong = post("CLM-1001/payment", {"amount": 400.0})
    assert wrong.status_code == 409
    assert wrong.json()["detail"] == (
        "A payment of $400.00 doesn't match the approved payout of $420.00"
    )
    paid = post("CLM-1001/payment", {"amount": 420.0})
    assert paid.status_code == 200
    assert paid.json()["signed_off_by"] is None
    assert post("CLM-1001/payment", {"amount": 420.0}).json() == paid.json()
    assert claim("CLM-1001")["payment"] == paid.json()
    assert payments() == 1


def test_racing_payments_pay_once():
    decide("CLM-1001", APPROVE_420)
    barrier = Barrier(2)

    def pay(_: int) -> claims.Payment:
        with db.connect() as connection:
            barrier.wait()
            return claims.pay_claim(
                "CLM-1001", claims.NewPayment(amount=420.0), connection
            )

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(pay, range(2))
    assert first == second
    assert payments() == 1


def test_racing_decisions_decide_once():
    post("CLM-1001/start")
    barrier = Barrier(2)

    def record(_: int) -> claims.ClaimState:
        with db.connect() as connection:
            barrier.wait()
            return claims.record_decision(
                "CLM-1001", claims.NewDecision.model_validate(APPROVE_420), connection
            )

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(record, range(2))
    assert first == second
    assert first.status == "decided"


def test_a_declined_claim_is_not_paid():
    assert decide("CLM-1001", DECLINE)["status"] == "decided"
    refused = post("CLM-1001/payment", {"amount": 420.0})
    assert refused.status_code == 409
    assert refused.json()["detail"] == "CLM-1001 isn't approved, so it can't be paid"


def test_the_same_decision_again_changes_nothing():
    first = decide("CLM-1001", APPROVE_420)
    assert post("CLM-1001/decision", APPROVE_420).json() == first
    different = post("CLM-1001/decision", DECLINE)
    assert different.status_code == 409
    assert different.json()["detail"] == (
        "CLM-1001 already has a different decision: approve $420.00"
    )


def test_moves_the_workflow_refuses():
    refusals = {
        "CLM-1001/decision": "CLM-1001 is waiting; to decide it must be in progress",
        "CLM-1002/sign-off": (
            "CLM-1002 is waiting; to sign off it must be waiting for sign-off"
        ),
    }
    assert (
        post("CLM-1001/decision", APPROVE_420).json()["detail"]
        == (refusals["CLM-1001/decision"])
    )
    assert (
        post("CLM-1002/sign-off", {"handler_id": "HND-01"}).json()["detail"]
        == (refusals["CLM-1002/sign-off"])
    )
    decide("CLM-1003", DECLINE)
    started = post("CLM-1003/start")
    assert started.status_code == 409
    assert started.json()["detail"] == (
        "CLM-1003 is decided; to start it must be in progress or waiting"
    )


def test_sign_off_needs_a_handler_who_can():
    decide("CLM-1003", APPROVE_1250)
    assert post("CLM-1003/sign-off", {"handler_id": "HND-99"}).status_code == 404
    with db.connect() as connection:
        connection.execute(
            "UPDATE handlers SET data = json_set(data, '$.can_approve_over_limit',"
            " json('false')) WHERE handler_id = 'HND-03'"
        )
    refused = post("CLM-1003/sign-off", {"handler_id": "HND-03"})
    assert refused.status_code == 403
    assert claim("CLM-1003")["status"] == "waiting_for_sign_off"


def test_decisions_that_are_not_valid():
    post("CLM-1001/start")
    for decision in [
        {**APPROVE_420, "outcome": "maybe"},
        {**DECLINE, "payout": 50.0},
        {**APPROVE_420, "payout": -1.0},
        {**APPROVE_420, "reasons": ""},
    ]:
        assert post("CLM-1001/decision", decision).status_code == 422
    assert claim("CLM-1001")["status"] == "in_progress"


def test_unknown_claims_are_not_found():
    for path, body in [
        ("CLM-9999/start", None),
        ("CLM-9999/decision", APPROVE_420),
        ("CLM-9999/payment", {"amount": 420.0}),
        (
            "CLM-9999/steps",
            {"thread_id": "t", "kind": "reply", "name": "", "content": ""},
        ),
    ]:
        assert post(path, body).status_code == 404
    assert client.get("/api/v1/claims/CLM-9999/steps").status_code == 404


def test_steps():
    for content in ["Reading the claim", "Deciding"]:
        post(
            "CLM-1001/steps",
            {"thread_id": "thread-1", "kind": "reply", "name": "", "content": content},
        )
    steps = client.get("/api/v1/claims/CLM-1001/steps").json()
    assert [s["content"] for s in steps] == ["Reading the claim", "Deciding"]
    assert {s["thread_id"] for s in steps} == {"thread-1"}
    assert steps[0]["step_id"] < steps[1]["step_id"]


def test_the_queue_shows_decisions():
    decide("CLM-1001", APPROVE_420)
    decide("CLM-1002", DECLINE)
    queue = {c["claim_id"]: c for c in client.get("/api/v1/claims").json()}
    assert (queue["CLM-1001"]["outcome"], queue["CLM-1001"]["payout"]) == (
        "approve",
        420.0,
    )
    assert queue["CLM-1002"]["outcome"] == "decline"
    assert queue["CLM-1003"]["outcome"] is None


def test_seed_puts_every_claim_back():
    decide("CLM-1001", APPROVE_420)
    seed.seed()
    assert {c["status"] for c in client.get("/api/v1/claims").json()} == {"waiting"}
