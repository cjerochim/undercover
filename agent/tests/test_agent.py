import json
from typing import Any

import pytest
from langchain_core.messages import AIMessage

from agent import claim_agent
from agent.tests.stubs import (
    api,
    approves,
    call,
    claim,
    decision,
    failing,
    results,
    steps,
    stub,
)


def test_approval_under_the_limit_is_paid():
    assert claim_agent.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0)) == (
        "Approved CLM-1001."
    )
    decided = claim("CLM-1001")
    assert decided["status"] == "decided"
    assert decided["decision"]["outcome"] == "approve"
    assert decided["payment"]["amount"] == 420.0


def test_approval_over_the_limit_waits_for_sign_off():
    claim_agent.run("CLM-1003", "thread-1", approves("CLM-1003", 1250.0))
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
    claim_agent.run("CLM-1002", "thread-1", model)
    declined = claim("CLM-1002")
    assert declined["status"] == "decided"
    assert declined["decision"]["outcome"] == "decline"
    assert declined["payment"] is None


def test_a_repeated_payment_gets_the_same_payment_back():
    claim_agent.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0, payments=2))
    first, second = results("CLM-1001", "pay_claim")
    assert first == second
    assert not first.startswith("Refused")


def test_every_step_is_recorded_in_order():
    claim_agent.run("CLM-1001", "thread-7", approves("CLM-1001", 420.0))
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


def test_the_instructions_come_from_the_api(monkeypatch: pytest.MonkeyPatch) -> None:
    prompts: list[str] = []
    create_agent = claim_agent.create_agent  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]

    def spy(model: Any, tools: Any, system_prompt: str, middleware: Any) -> Any:
        prompts.append(system_prompt)
        return create_agent(
            model, tools=tools, system_prompt=system_prompt, middleware=middleware
        )

    monkeypatch.setattr(claim_agent, "create_agent", spy)
    claim_agent.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0))
    assert prompts == [api.get("/agent/instructions").json()["claim"]]
    assert prompts[0].startswith("# Working a claim")


def test_a_decided_claim_is_not_worked_again():
    claim_agent.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0))
    assert claim_agent.run("CLM-1001", "thread-2", stub()) == (
        "Refused: CLM-1001 is decided; to start it must be in progress or waiting"
    )


def test_model_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert claim_agent.model().model_name == "deepseek/deepseek-v4.1-flash"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert claim_agent.model().model_name == "openrouter/free"


def test_the_policy_and_history_come_from_the_claim():
    policy = json.loads(claim_agent.get_policy.invoke({"claim_id": "CLM-1001"}))
    assert policy["policy_id"] == "POL-2001"
    history = json.loads(claim_agent.get_claim_history.invoke({"claim_id": "CLM-1001"}))
    assert [c["claim_id"] for c in history] == ["CLM-0412"]
    assert claim_agent.get_claim_history.invoke({"claim_id": "CLM-1006"}) == "[]"
    assert claim_agent.get_policy.invoke({"claim_id": "CLM-9999"}) == (
        "Refused: CLM-9999 not found"
    )


def test_the_documents_are_read_by_section():
    contents = claim_agent.list_sections.invoke({"document": "claims_manual"})
    assert contents.splitlines()[9] == "10. Meals without receipts"
    section = claim_agent.read_section.invoke(
        {"document": "claims_manual", "number": 10}
    )
    assert section.startswith("## 10. Meals without receipts")
    assert "## 11." not in section
    assert claim_agent.read_section.invoke(
        {"document": "policy_wording", "number": 13}
    ) == ("Refused: Section 13 of policy_wording not found")


def test_the_sections_read_are_steps_on_the_claim():
    claim_agent.run("CLM-1001", "thread-1", approves("CLM-1001", 420.0))
    assert results("CLM-1001", "read_section")[0].startswith("## 3. Trip Delay")


def test_a_decided_claim_reports_its_decision():
    assert claim_agent.work_claim_once("CLM-1001", approves("CLM-1001", 420.0)) == (
        "CLM-1001 decided: approve $420.00"
    )
    assert (
        claim_agent.work_claim_once("CLM-9999", stub()) == "Refused: CLM-9999 not found"
    )


def test_a_claim_that_fails_goes_back_in_the_queue():
    model = failing(call("get_claim", claim_id="CLM-1001"))
    assert claim_agent.work_claim_once("CLM-1001", model) == (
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
    assert claim_agent.work_claim_once("CLM-1001", model) == (
        "CLM-1001 failed (The claim agent stopped without recording a decision),"
        " back in the queue"
    )
    assert claim("CLM-1001")["status"] == "waiting"


def test_a_claim_that_fails_twice_is_left_for_a_handler():
    claim_agent.work_claim_once("CLM-1001", failing())
    assert claim_agent.work_claim_once("CLM-1001", failing()).endswith(
        "left for a handler"
    )
    assert claim("CLM-1001")["status"] == "needs_handler"


def test_a_failure_after_the_decision_leaves_the_claim_decided():
    model = failing(decision("CLM-1002", "decline", 0.0))
    assert claim_agent.work_claim_once("CLM-1002", model) == (
        "CLM-1002 decided: decline $0.00"
    )
    assert claim("CLM-1002")["decision"]["outcome"] == "decline"
    assert steps("CLM-1002")[-1]["kind"] == "error"


def test_a_model_that_loops_fails_the_claim():
    model = stub(*[call("get_claim", claim_id="CLM-1001") for _ in range(31)])
    assert "ModelCallLimitExceededError" in claim_agent.work_claim_once(
        "CLM-1001", model
    )
    assert claim("CLM-1001")["status"] == "waiting"
