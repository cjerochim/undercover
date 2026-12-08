"""The queue agent: one run works the queue, handing each claim to a claim agent."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Lock
from typing import Any, Literal

from langchain.agents import create_agent  # pyright: ignore[reportUnknownVariableType]
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel

from agent.api import get, post
from agent.claim_agent import model, retries, work_claim_once

SHOWN = ["claim_id", "claim_type", "summary", "amount_claimed", "submitted_on"]


class Todo(BaseModel):
    content: str
    status: Literal["pending", "in_progress", "done", "left_for_handler"]


@dataclass
class Run:
    """A run of the queue: its cap, its scope and the claims it has taken."""

    run_id: int
    cap: int
    scope: list[str]
    claim_llm: Callable[[str], BaseChatModel | None]
    report: Callable[[str], None]
    taken: set[str] = field(default_factory=set[str])
    lock: Lock = field(default_factory=Lock)

    def waiting(self) -> list[dict[str, Any]]:
        """Return the waiting claims within the run's scope."""
        return [
            c
            for c in get("/claims")
            if c["status"] == "waiting"
            and (not self.scope or c["claim_id"] in self.scope)
        ]

    def take(self, claim_id: str) -> str:
        """Take a claim for the run, or say why the run can't."""
        with self.lock:
            if claim_id not in [c["claim_id"] for c in self.waiting()]:
                return f"Refused: {claim_id} isn't waiting among this run's claims"
            if claim_id not in self.taken and len(self.taken) >= self.cap:
                return (
                    f"Refused: this run is capped at {self.cap} claims"
                    f" and has taken {len(self.taken)}"
                )
            self.taken.add(claim_id)
            return ""

    def missed(self) -> list[str]:
        """Return the waiting claims the run should still work: retries, then room."""
        room = len(self.taken) < self.cap
        return [
            c["claim_id"] for c in self.waiting() if room or c["claim_id"] in self.taken
        ]


def tools(run: Run) -> list[BaseTool]:
    """Give the queue agent its tools for this run."""

    @tool
    def list_waiting_claims() -> str:
        """List the waiting claims this run may work, with its cap and claims taken."""
        claims = [{key: c[key] for key in SHOWN} for c in run.waiting()]
        return json.dumps({"cap": run.cap, "taken": len(run.taken), "claims": claims})

    @tool
    def write_todos(todos: list[Todo]) -> str:
        """Write your whole to-do list for the run, replacing the one before."""
        post(f"/runs/{run.run_id}/todos", {"todos": [t.model_dump() for t in todos]})
        return f"Saved {len(todos)} to-dos."

    @tool
    def work_claim(claim_id: str) -> str:
        """Hand a claim to a claim agent, which works it and reports back in a line."""
        result = run.take(claim_id) or work_claim_once(
            claim_id, run.claim_llm(claim_id)
        )
        run.report(result)
        return result

    @tool
    def finish_run(summary: str) -> str:
        """Finish the run with a short summary for the handlers."""
        missed = run.missed()
        if missed:
            return (
                f"Refused: these claims are still waiting within the run's cap:"
                f" {', '.join(missed)}. Work them, then finish."
            )
        post(f"/runs/{run.run_id}/finish", {"summary": summary})
        return "The run is finished."

    return [list_waiting_claims, write_todos, work_claim, finish_run]


def run_queue(
    cap: int,
    claim_ids: list[str],
    llm: BaseChatModel | None = None,
    claim_llm: Callable[[str], BaseChatModel | None] = lambda _: None,
    report: Callable[[str], None] = print,
) -> str:
    """Work the queue, or the named claims, up to the cap; return the run's summary."""
    started = post("/runs", {"cap": cap})
    run = Run(started["run_id"], cap, claim_ids, claim_llm, report)
    agent = create_agent(
        llm or model(),
        tools=tools(run),
        system_prompt=get("/agent/instructions")["queue"],
        middleware=[retries()],
    )
    request = (
        f"Work these claims: {', '.join(claim_ids)}."
        if claim_ids
        else f"Work the queue, up to {cap} claims."
    )
    result = agent.invoke(  # pyright: ignore[reportUnknownMemberType]
        {"messages": [{"role": "user", "content": request}]},
        config={"recursion_limit": 40 + 12 * cap},
    )
    latest = get("/runs/latest")
    if latest["status"] == "running":
        reply = result["messages"][-1].text or "The run ended without a summary."
        latest = post(f"/runs/{run.run_id}/finish", {"summary": reply})
    return latest["summary"]
