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


def failing(*replies: AIMessage) -> StubModel:
    """A stub model that gives its replies, then fails as a timed-out model would."""

    def messages():
        yield from replies
        raise TimeoutError("The model took too long")

    return StubModel(messages=messages())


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
        call("list_sections", document="policy_wording"),
        call("read_section", document="policy_wording", number=3),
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
        ("tool_call", "list_sections"),
        ("tool_result", "list_sections"),
        ("tool_call", "read_section"),
        ("tool_result", "read_section"),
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

    def spy(model, tools, system_prompt, middleware):
        prompts.append(system_prompt)
        return create_agent(
            model, tools=tools, system_prompt=system_prompt, middleware=middleware
        )

    monkeypatch.setattr(main, "create_agent", spy)
    main.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0))
    assert prompts == [api.get("/agent/instructions").json()["claim"]]
    assert prompts[0].startswith("# Working a claim")


def test_a_decided_claim_is_not_worked_again():
    main.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0))
    assert main.run("CLM-1001", "thread-2", stub()) == (
        "Refused: CLM-1001 is decided; to start it must be in progress or waiting"
    )


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "deepseek/deepseek-v4.1-flash"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"


def test_the_command_line_works_the_waiting_claims(monkeypatch, capsys):
    main.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0))
    worked = []
    monkeypatch.setattr(
        cli, "work_claim_once", lambda claim_id: worked.append(claim_id) or claim_id
    )
    cli.main([])
    assert len(worked) == 24
    assert "CLM-1001" not in worked
    assert capsys.readouterr().out.splitlines()[0] == "CLM-1002"


def test_the_command_line_works_the_named_claims(monkeypatch, capsys):
    monkeypatch.setattr(
        cli,
        "work_claim_once",
        lambda claim_id: main.work_claim_once(claim_id, approves(claim_id, 1250.0)),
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


def test_the_documents_are_read_by_section():
    contents = main.list_sections.invoke({"document": "claims_manual"})
    assert contents.splitlines()[9] == "10. Meals without receipts"
    section = main.read_section.invoke({"document": "claims_manual", "number": 10})
    assert section.startswith("## 10. Meals without receipts")
    assert "## 11." not in section
    assert main.read_section.invoke({"document": "policy_wording", "number": 13}) == (
        "Refused: Section 13 of policy_wording not found"
    )


def test_the_sections_read_are_steps_on_the_claim():
    main.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0))
    assert results("CLM-1001", "read_section")[0].startswith("## 3. Trip Delay")


def test_a_decided_claim_reports_its_decision():
    assert main.work_claim_once("CLM-1001", approves("CLM-1001", 420.0)) == (
        "CLM-1001 decided: approve $420.00"
    )
    assert main.work_claim_once("CLM-9999", stub()) == "Refused: CLM-9999 not found"


def test_a_claim_that_fails_goes_back_in_the_queue():
    model = failing(call("get_claim", claim_id="CLM-1001"))
    assert main.work_claim_once("CLM-1001", model) == (
        "CLM-1001 failed (TimeoutError: The model took too long), back in the queue"
    )
    assert claim("CLM-1001")["status"] == "waiting"
    recorded = steps("CLM-1001")
    assert [(s["kind"], s["name"]) for s in recorded] == [
        ("tool_call", "get_claim"),
        ("tool_result", "get_claim"),
        ("error", ""),
    ]
    assert recorded[-1]["content"] == "TimeoutError: The model took too long"


def test_a_claim_with_no_decision_goes_back_in_the_queue():
    model = stub(AIMessage(content="I'm not sure what to do."))
    assert main.work_claim_once("CLM-1001", model) == (
        "CLM-1001 failed (The claim agent stopped without recording a decision),"
        " back in the queue"
    )
    assert claim("CLM-1001")["status"] == "waiting"


def test_a_claim_that_fails_twice_is_left_for_a_handler():
    main.work_claim_once("CLM-1001", failing())
    assert main.work_claim_once("CLM-1001", failing()).endswith("left for a handler")
    assert claim("CLM-1001")["status"] == "needs_handler"


def test_a_failure_after_the_decision_leaves_the_claim_decided():
    model = failing(decision("CLM-1002", "decline", 0.0))
    assert main.work_claim_once("CLM-1002", model) == (
        "CLM-1002 decided: decline $0.00"
    )
    assert claim("CLM-1002")["decision"]["outcome"] == "decline"
    assert steps("CLM-1002")[-1]["kind"] == "error"


def test_a_model_that_loops_fails_the_claim():
    model = stub(*[call("get_claim", claim_id="CLM-1001") for _ in range(31)])
    assert "ModelCallLimitExceededError" in main.work_claim_once("CLM-1001", model)
    assert claim("CLM-1001")["status"] == "waiting"
