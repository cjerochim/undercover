"""The UnderCover Agent."""

import json
import os
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

API_URL = "http://localhost:8000/api/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"


def backend() -> httpx.Client:
    """Return a client for the UnderCover API."""
    return httpx.Client(base_url=API_URL, timeout=30)


def answer(response: httpx.Response) -> Any:
    """Return a response's JSON, or the backend's reason for refusing the request."""
    if response.is_client_error:
        return f"Refused: {response.json()['detail']}"
    response.raise_for_status()
    return response.json()


def get(path: str) -> Any:
    """Read from the UnderCover API."""
    with backend() as client:
        return answer(client.get(path))


def post(path: str, body: dict[str, Any]) -> Any:
    """Send a change to the UnderCover API."""
    with backend() as client:
        return answer(client.post(path, json=body))


def text(result: Any) -> str:
    """Hand the model a result as text, so an empty list still reads as an answer."""
    return result if isinstance(result, str) else json.dumps(result)


def linked(claim_id: str, field: str, path: str) -> str:
    """Read the record a claim points to, so the agent never has to guess its id."""
    claim = get(f"/claims/{claim_id}")
    return text(claim if isinstance(claim, str) else get(path.format(claim[field])))


@tool
def get_claim(claim_id: str) -> str:
    """Read a claim: the customer's story, the items claimed and the documents."""
    return text(get(f"/claims/{claim_id}"))


@tool
def get_policy(claim_id: str) -> str:
    """Read the policy behind a claim: its plan's limits, add-ons and trip."""
    return linked(claim_id, "policy_id", "/policies/{}")


@tool
def get_claim_history(claim_id: str) -> str:
    """Read the earlier claims of the customer behind a claim."""
    return linked(claim_id, "customer_id", "/customers/{}/claims")


@tool
def get_policy_wording() -> str:
    """Read the policy wording, which every decision follows."""
    return get("/policy-wording")["text"]


@tool
def record_decision(
    claim_id: str,
    outcome: Literal["approve", "decline", "refer"],
    payout: float,
    reasons: str,
    policy_section: str,
) -> str:
    """Record your decision on a claim, once.

    The payout is zero unless you approve. Give the reasons in two or three
    sentences, and the section of the policy wording the decision rests on.
    """
    return text(
        post(
            f"/claims/{claim_id}/decision",
            {
                "outcome": outcome,
                "payout": payout,
                "reasons": reasons,
                "policy_section": policy_section,
            },
        )
    )


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim its payout."""
    return text(post(f"/claims/{claim_id}/payment", {"amount": amount}))


TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    get_policy_wording,
    record_decision,
    pay_claim,
]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def steps(message: BaseMessage) -> list[dict[str, str]]:
    """Turn one of the agent's messages into the steps the dashboard shows."""
    if isinstance(message, ToolMessage):
        return [
            {"kind": "tool_result", "name": message.name or "", "content": message.text}
        ]
    found = [{"kind": "reply", "name": "", "content": message.text}]
    if isinstance(message, AIMessage):
        found += [
            {"kind": "tool_call", "name": c["name"], "content": json.dumps(c["args"])}
            for c in message.tool_calls
        ]
    return [step for step in found if step["content"]]


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim, recording each step as it happens, and return the final reply."""
    started = post(f"/claims/{claim_id}/start", {})
    if isinstance(started, str):
        return started
    agent = create_agent(
        llm or model(),
        tools=TOOLS,
        system_prompt=get("/agent/instructions")["text"],
    )
    seen = 1  # the request below
    reply = ""
    for state in agent.stream(
        {"messages": [{"role": "user", "content": f"Decide claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="values",
    ):
        for message in state["messages"][seen:]:
            for step in steps(message):
                post(f"/claims/{claim_id}/steps", {"thread_id": thread_id, **step})
            reply = message.text
        seen = len(state["messages"])
    return reply
