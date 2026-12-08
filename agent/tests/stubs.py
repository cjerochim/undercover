"""Stub models and helpers shared by the agent tests. No model is ever called."""

from collections.abc import Iterator
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from backend.main import app

api = TestClient(app, base_url="http://testserver/api/v1")


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools: Any, **kwargs: Any) -> "StubModel":
        return self


def call(name: str, **args: Any) -> AIMessage:
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": uuid4().hex}]
    )


def stub(*replies: AIMessage) -> StubModel:
    return StubModel(messages=iter(replies))


def failing(*replies: AIMessage) -> StubModel:
    """A stub model that gives its replies, then fails as a timed-out model would."""

    def messages() -> Iterator[AIMessage]:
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


def claim(claim_id: str) -> dict[str, Any]:
    return api.get(f"/claims/{claim_id}").json()


def steps(claim_id: str) -> list[dict[str, Any]]:
    return api.get(f"/claims/{claim_id}/steps").json()


def results(claim_id: str, name: str) -> list[str]:
    return [
        s["content"]
        for s in steps(claim_id)
        if s["kind"] == "tool_result" and s["name"] == name
    ]
