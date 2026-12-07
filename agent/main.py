"""The UnderCover Agent."""

import json
import os
from typing import Any, Literal
from uuid import uuid4

import httpx
import openai
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

API_URL = "http://localhost:8000/api/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
# Errors from the model provider that are worth another try.
TRANSIENT_ERRORS = (
    openai.APIConnectionError,
    openai.RateLimitError,
    openai.InternalServerError,
)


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


Document = Literal["policy_wording", "claims_manual"]


@tool
def list_sections(document: Document) -> str:
    """List the numbered sections of the policy wording or the claims manual."""
    return "\n".join(
        f"{s['number']}. {s['title']}" for s in get(f"/documents/{document}")
    )


@tool
def read_section(document: Document, number: int) -> str:
    """Read one numbered section of the policy wording or the claims manual."""
    section = get(f"/documents/{document}/sections/{number}")
    return text(section if isinstance(section, str) else section["text"])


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
    list_sections,
    read_section,
    record_decision,
    pay_claim,
]


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=120,
    )


def retries() -> AgentMiddleware[Any, Any]:
    """Try a model call again after a timeout or an error from the provider."""
    return ModelRetryMiddleware(
        max_retries=3, retry_on=TRANSIENT_ERRORS, on_failure="error"
    )


# A claim agent that makes this many model calls is stuck, so the claim fails.
CALL_LIMIT: AgentMiddleware[Any, Any] = ModelCallLimitMiddleware(
    run_limit=30, exit_behavior="error"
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
        system_prompt=get("/agent/instructions")["claim"],
        middleware=[retries(), CALL_LIMIT],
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


def line(claim: dict[str, Any]) -> str:
    """Sum up where a claim stands in one line."""
    decision = claim["decision"]
    outcome = (
        f"{decision['outcome']} ${decision['payout']:,.2f}"
        if decision
        else "no decision"
    )
    return f"{claim['claim_id']} {claim['status'].replace('_', ' ')}: {outcome}"


def work_claim_once(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work a claim from a clean start; put it back if it fails before a decision."""
    thread_id = uuid4().hex
    problem = ""
    try:
        run(claim_id, thread_id, llm)
    except Exception as error:  # a long run meets timeouts and failed steps
        problem = f"{type(error).__name__}: {error}"
    claim = get(f"/claims/{claim_id}")
    if isinstance(claim, str):
        return claim
    if claim["status"] == "in_progress":
        problem = problem or "The claim agent stopped without recording a decision"
    if problem:
        step = {"thread_id": thread_id, "kind": "error", "name": "", "content": problem}
        post(f"/claims/{claim_id}/steps", step)
    if claim["status"] != "in_progress":
        return line(claim)
    released = post(f"/claims/{claim_id}/release", {})
    where = (
        "left for a handler"
        if released["status"] == "needs_handler"
        else "back in the queue"
    )
    return f"{claim_id} failed ({problem[:200]}), {where}"
