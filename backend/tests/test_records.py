import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import db, seed
from backend.main import app

client = TestClient(app)

API_SNAPSHOT = Path(__file__).parent / "openapi.json"


def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert client.get("/api/health").status_code == 404


def test_seed_says_what_went_in(capsys: pytest.CaptureFixture[str]) -> None:
    seed.main()
    assert capsys.readouterr().out == (
        "Seeded 25 claims, 50 policies, 49 customers, 3 plans, 3 add-ons, 3 handlers\n"
    )


def test_backend_seeds_a_missing_database():
    db.path().unlink()
    with TestClient(app) as started:
        assert len(started.get("/api/v1/claims").json()) == 25


def test_list_claims():
    claims = client.get("/api/v1/claims").json()
    assert len(claims) == 25
    assert {c["status"] for c in claims} == {"waiting"}
    assert claims[0] == {
        "claim_id": "CLM-1001",
        "summary": "Flight home canceled by the airline, rebooked the next morning",
        "claim_type": "trip_delay",
        "customer_name": "Maya Patel",
        "plan": "premium",
        "amount_claimed": 420.0,
        "submitted_on": "2026-06-24",
        "status": "waiting",
        "outcome": None,
        "payout": None,
    }


def test_get_claim():
    claim = client.get("/api/v1/claims/CLM-1001").json()
    assert claim["customer_name"] == "Maya Patel"
    assert claim["story"].startswith("My flight home from Rome")
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["status"] == "waiting"
    assert claim["decision"] is None
    assert claim["payment"] is None


def test_get_policy():
    policy = client.get("/api/v1/policies/POL-2001").json()
    assert policy["plan"]["plan"] == "premium"
    assert policy["plan"]["trip_delay_max"] == 800.0
    assert policy["plan"]["deductible"] == 50.0
    assert policy["add_ons"] == []


def test_get_policy_with_add_ons():
    policies = seed.load("policies.json")
    with_add_on = next(p for p in policies if "electronics_plus" in p["add_ons"])
    policy = client.get(f"/api/v1/policies/{with_add_on['policy_id']}").json()
    electronics = next(
        a for a in policy["add_ons"] if a["add_on"] == "electronics_plus"
    )
    assert electronics["electronics_per_item_limit"] == 1200.0


def test_claim_history_leaves_out_personal_data():
    response = client.get("/api/v1/customers/CUS-3001/claims")
    history = response.json()
    assert [c["claim_id"] for c in history] == ["CLM-0412"]
    for detail in ["email", "phone", "address", "date_of_birth", "Jersey City"]:
        assert detail not in response.text


def test_the_documents_are_listed_by_section():
    manual = client.get("/api/v1/documents/claims_manual").json()
    assert len(manual) == 14
    assert manual[8] == {"number": 9, "title": "Repeat claims"}
    assert len(client.get("/api/v1/documents/policy_wording").json()) == 12


def test_a_section_is_read_on_its_own():
    section = client.get("/api/v1/documents/claims_manual/sections/10").json()
    assert section["title"] == "Meals without receipts"
    assert section["text"].startswith("## 10. Meals without receipts\n")
    assert "flat $35 per traveler" in section["text"]
    assert "## 11." not in section["text"]
    last = client.get("/api/v1/documents/policy_wording/sections/12").json()
    assert last["text"].rstrip().endswith("named as a traveler on your policy record.")


def test_unknown_documents_and_sections_are_not_found():
    assert client.get("/api/v1/documents/policy_wording/sections/13").status_code == (
        404
    )
    assert client.get("/api/v1/documents/handbook").status_code == 422
    assert client.get("/api/v1/policy-wording").status_code == 404


def test_the_instructions_for_both_agents():
    instructions = client.get("/api/v1/agent/instructions").json()
    assert instructions["queue"].startswith("# Running the queue")
    assert instructions["claim"].startswith("# ")


def test_list_handlers():
    handlers = client.get("/api/v1/handlers").json()
    assert [h["name"] for h in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]
    assert "email" not in handlers[0]


def test_unknown_records_are_not_found():
    for path in [
        "/api/v1/claims/CLM-9999",
        "/api/v1/policies/POL-9999",
        "/api/v1/customers/CUS-9999/claims",
    ]:
        response = client.get(path)
        assert response.status_code == 404
        assert response.json()["detail"].endswith("not found")


def test_every_operation_follows_the_api_rules():
    schema = client.get("/openapi.json").json()
    models = schema["components"]["schemas"]
    for path, operations in schema["paths"].items():
        assert path.startswith("/api/v1/")
        for operation in operations.values():
            assert operation["operationId"]
            assert operation["description"]
            assert "\n" not in operation["description"]
            assert all(p["required"] for p in operation.get("parameters", []))
            if "requestBody" in operation:
                assert operation["requestBody"]["required"]
                body = operation["requestBody"]["content"]["application/json"]
                model = models[body["schema"]["$ref"].split("/")[-1]]
                assert set(model["properties"]) == set(model["required"])


def test_the_api_matches_its_snapshot():
    """An API change is deliberate: delete openapi.json and rerun to record it."""
    schema = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    if not API_SNAPSHOT.exists():
        API_SNAPSHOT.write_text(schema, encoding="utf-8")
    assert schema == API_SNAPSHOT.read_text(encoding="utf-8")
