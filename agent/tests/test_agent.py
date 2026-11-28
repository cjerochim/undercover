import json
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main
from backend.main import app

api = TestClient(app, base_url="http://testserver/api/v1")


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


@pytest.fixture(autouse=True)
def backend(monkeypatch):
    monkeypatch.setattr(
        main, "backend", lambda: TestClient(app, base_url="http://testserver/api/v1")
    )


def call(name: str, **args: Any) -> AIMessage:
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": uuid4().hex}]
    )


def stub(*replies: AIMessage) -> StubModel:
    return StubModel(messages=iter(replies))


def decision(claim_id: str, outcome: str, payout: float) -> AIMessage:
    return call(
        "record_decision",
        claim_id=claim_id,
        outcome=outcome,
        payout=payout,
        reasons="The policy wording covers this claim.",
        policy_section="Section 3, Trip Delay",
    )


def approves(claim_id: str, payout: float, payments: int = 1) -> StubModel:
    return stub(
        call("get_claim", claim_id=claim_id),
        call("get_policy", claim_id=claim_id),
        call("get_claim_history", claim_id=claim_id),
        call("get_policy_wording"),
        decision(claim_id, "approve", payout),
        *[call("pay_claim", claim_id=claim_id, amount=payout) for _ in range(payments)],
        AIMessage(content=f"Approved {claim_id}."),
    )


def claim(claim_id: str) -> dict:
    return api.get(f"/claims/{claim_id}").json()


def steps(claim_id: str) -> list[dict]:
    return api.get(f"/claims/{claim_id}/steps").json()


def results(claim_id: str, name: str) -> list[str]:
    return [
        s["content"]
        for s in steps(claim_id)
        if s["kind"] == "tool_result" and s["name"] == name
    ]


def test_approval_under_the_limit_is_paid():
    assert main.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0)) == (
        "Approved CLM-1001."
    )
    decided = claim("CLM-1001")
    assert decided["status"] == "decided"
    assert decided["decision"]["outcome"] == "approve"
    assert decided["payment"]["amount"] == 420.0


def test_approval_over_the_limit_waits_for_sign_off():
    main.run("CLM-1003", "thread-1", approves("CLM-1003", 1250.0))
    waiting = claim("CLM-1003")
    assert waiting["status"] == "waiting_for_sign_off"
    assert waiting["payment"] is None
    assert results("CLM-1003", "pay_claim") == [
        "Refused: A payout over $1,000.00 waits for a handler's sign-off"
    ]


def test_decline_is_not_paid():
    model = stub(
        call("get_claim", claim_id="CLM-1002"),
        decision("CLM-1002", "decline", 0.0),
        AIMessage(content="Declined."),
    )
    main.run("CLM-1002", "thread-1", model)
    declined = claim("CLM-1002")
    assert declined["status"] == "decided"
    assert declined["decision"]["outcome"] == "decline"
    assert declined["payment"] is None


def test_a_repeated_payment_gets_the_same_payment_back():
    main.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0, payments=2))
    first, second = results("CLM-1001", "pay_claim")
    assert first == second
    assert not first.startswith("Refused")


def test_every_step_is_recorded_in_order():
    main.run("CLM-1001", "thread-7", approves("CLM-1001", 420.0))
    recorded = steps("CLM-1001")
    assert [(s["kind"], s["name"]) for s in recorded] == [
        ("tool_call", "get_claim"),
        ("tool_result", "get_claim"),
        ("tool_call", "get_policy"),
        ("tool_result", "get_policy"),
        ("tool_call", "get_claim_history"),
        ("tool_result", "get_claim_history"),
        ("tool_call", "get_policy_wording"),
        ("tool_result", "get_policy_wording"),
        ("tool_call", "record_decision"),
        ("tool_result", "record_decision"),
        ("tool_call", "pay_claim"),
        ("tool_result", "pay_claim"),
        ("reply", ""),
    ]
    assert {s["thread_id"] for s in recorded} == {"thread-7"}
    assert recorded[0]["content"] == '{"claim_id": "CLM-1001"}'
    assert "Maya Patel" in recorded[1]["content"]


def test_the_instructions_come_from_the_api(monkeypatch):
    prompts = []
    create_agent = main.create_agent

    def spy(model, tools, system_prompt):
        prompts.append(system_prompt)
        return create_agent(model, tools=tools, system_prompt=system_prompt)

    monkeypatch.setattr(main, "create_agent", spy)
    main.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0))
    assert prompts == [api.get("/agent/instructions").json()["text"]]
    assert prompts[0].startswith("# The UnderCover Agent")


def test_a_decided_claim_is_not_worked_again():
    main.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0))
    assert main.run("CLM-1001", "thread-2", stub()) == (
        "Refused: CLM-1001 is decided; to start it must be in progress or waiting"
    )


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_the_command_line_works_the_waiting_claims(monkeypatch, capsys):
    main.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0))
    worked = []
    monkeypatch.setattr(cli, "run", lambda claim_id, _: worked.append(claim_id))
    cli.main([])
    assert len(worked) == 24
    assert "CLM-1001" not in worked
    assert capsys.readouterr().out.splitlines()[0] == "CLM-1002 waiting: no decision"


def test_the_command_line_works_the_named_claims(monkeypatch, capsys):
    monkeypatch.setattr(
        cli,
        "run",
        lambda claim_id, thread_id: main.run(
            claim_id, thread_id, approves(claim_id, 1250.0)
        ),
    )
    cli.main(["CLM-1003", "CLM-9999"])
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1003 waiting for sign off: approve $1,250.00",
        "Refused: CLM-9999 not found",
    ]


def test_the_policy_and_history_come_from_the_claim():
    policy = json.loads(main.get_policy.invoke({"claim_id": "CLM-1001"}))
    assert policy["policy_id"] == "POL-2001"
    history = json.loads(main.get_claim_history.invoke({"claim_id": "CLM-1001"}))
    assert [c["claim_id"] for c in history] == ["CLM-0412"]
    assert main.get_claim_history.invoke({"claim_id": "CLM-1006"}) == "[]"
    assert main.get_policy.invoke({"claim_id": "CLM-9999"}) == (
        "Refused: CLM-9999 not found"
    )
