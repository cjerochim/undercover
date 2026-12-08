from collections.abc import Callable, Sequence
from typing import Any

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import claim_agent, queue_agent
from agent.tests.stubs import api, approves, call, claim, failing, steps, stub

TODOS = [
    {"content": "Work CLM-1001", "status": "done"},
    {"content": "Check for missed claims and write the summary", "status": "done"},
]


def finish(summary: str) -> AIMessage:
    return call("finish_run", summary=summary)


def work(*claim_ids: str) -> list[AIMessage]:
    return [call("work_claim", claim_id=claim_id) for claim_id in claim_ids]


def claim_models(**failures: int):
    """Claim agents that fail a claim the given number of times, then approve it."""
    left = dict(failures)

    def model_for(claim_id: str):
        key = claim_id.replace("-", "_")
        if left.get(key):
            left[key] -= 1
            return failing()
        return approves(claim_id, 100.0)

    return model_for


def run(
    cap: int,
    *replies: AIMessage,
    claim_ids: Sequence[str] = (),
    claim_llm: Callable[[str], BaseChatModel | None] | None = None,
    report: Callable[[str], None] | None = None,
) -> str:
    return queue_agent.run_queue(
        cap,
        list(claim_ids),
        stub(*replies),
        claim_llm or claim_models(),
        report if report is not None else (lambda _: None),
    )


def latest() -> dict[str, Any]:
    return api.get("/runs/latest").json()


def statuses() -> dict[str, int]:
    counts: dict[str, int] = {}
    for c in api.get("/claims").json():
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    return counts


def test_the_to_do_list_is_stored():
    summary = run(
        1,
        call("list_waiting_claims"),
        call("write_todos", todos=[{**t, "status": "pending"} for t in TODOS]),
        *work("CLM-1001"),
        call("write_todos", todos=TODOS),
        finish("One claim approved for $100.00."),
        AIMessage(content="Done."),
    )
    assert summary == "One claim approved for $100.00."
    run_now = latest()
    assert run_now["status"] == "finished"
    assert run_now["cap"] == 1
    assert run_now["todos"] == TODOS
    assert claim("CLM-1001")["status"] == "decided"


def test_the_run_stops_at_its_cap():
    lines: list[str] = []
    run(
        2,
        *work("CLM-1001", "CLM-1002", "CLM-1003"),
        finish("Two claims approved."),
        AIMessage(content="Done."),
        report=lines.append,
    )
    assert lines == [
        "CLM-1001 decided: approve $100.00",
        "CLM-1002 decided: approve $100.00",
        "Refused: this run is capped at 2 claims and has taken 2",
    ]
    assert statuses() == {"decided": 2, "waiting": 23}


def test_a_failed_claim_does_not_stop_the_run():
    run(
        3,
        *work("CLM-1001", "CLM-1002", "CLM-1003"),
        AIMessage(content="Done."),
        claim_llm=claim_models(CLM_1002=1),
    )
    assert claim("CLM-1001")["status"] == "decided"
    assert claim("CLM-1002")["status"] == "waiting"
    assert claim("CLM-1003")["status"] == "decided"
    assert latest()["status"] == "finished"


def test_a_failed_claim_is_tried_again():
    lines: list[str] = []
    run(
        1,
        *work("CLM-1002"),
        finish("Too soon."),
        *work("CLM-1002"),
        finish("One claim approved after a retry."),
        AIMessage(content="Done."),
        claim_llm=claim_models(CLM_1002=1),
        report=lines.append,
    )
    assert lines == [
        "CLM-1002 failed (TimeoutError: The model took too long), back in the queue",
        "CLM-1002 decided: approve $100.00",
    ]
    assert claim("CLM-1002")["status"] == "decided"
    recorded = steps("CLM-1002")
    assert len({s["thread_id"] for s in recorded}) == 2
    assert [s["kind"] for s in recorded].count("error") == 1
    assert latest()["summary"] == "One claim approved after a retry."


def test_a_claim_that_fails_twice_is_left_for_a_handler():
    lines: list[str] = []
    run(
        1,
        *work("CLM-1001", "CLM-1001", "CLM-1001"),
        finish("One claim left for a handler."),
        AIMessage(content="Done."),
        claim_llm=claim_models(CLM_1001=2),
        report=lines.append,
    )
    assert lines[1].endswith("left for a handler")
    assert lines[2] == "Refused: CLM-1001 isn't waiting among this run's claims"
    assert claim("CLM-1001")["status"] == "needs_handler"
    assert latest()["summary"] == "One claim left for a handler."


def test_the_run_checks_for_missed_claims_before_it_finishes():
    run(
        2,
        *work("CLM-1001"),
        finish("Finished early."),
        *work("CLM-1002"),
        finish("Two claims approved."),
        AIMessage(content="Done."),
    )
    assert latest()["summary"] == "Two claims approved."
    assert statuses() == {"decided": 2, "waiting": 23}


def test_a_run_on_named_claims_finishes_when_none_is_left_waiting():
    claim_agent.work_claim_once("CLM-1003", approves("CLM-1003", 100.0))
    lines: list[str] = []
    run(
        2,
        *work("CLM-1002", "CLM-1001"),
        finish("One claim approved; CLM-1003 was already decided."),
        AIMessage(content="Done."),
        claim_ids=["CLM-1001", "CLM-1003"],
        report=lines.append,
    )
    assert lines == [
        "Refused: CLM-1002 isn't waiting among this run's claims",
        "CLM-1001 decided: approve $100.00",
    ]
    assert latest()["summary"] == "One claim approved; CLM-1003 was already decided."
    assert claim("CLM-1002")["status"] == "waiting"


def test_a_run_that_stops_without_finishing_is_finished():
    assert run(1, *work("CLM-1001"), AIMessage(content="All done.")) == "All done."
    assert latest()["status"] == "finished"


def test_the_queue_agent_gets_its_own_instructions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prompts: list[str] = []
    create_agent = queue_agent.create_agent  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]

    def spy(model: Any, tools: Any, system_prompt: str, middleware: Any) -> Any:
        prompts.append(system_prompt)
        return create_agent(
            model, tools=tools, system_prompt=system_prompt, middleware=middleware
        )

    monkeypatch.setattr(queue_agent, "create_agent", spy)
    run(1, AIMessage(content="Nothing to do."))
    assert prompts == [api.get("/agent/instructions").json()["queue"]]
    assert prompts[0].startswith("# Running the queue")


def test_the_command_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[tuple[int, list[str]]] = []

    def run_queue(cap: int, claim_ids: list[str]) -> str:
        calls.append((cap, claim_ids))
        return "Done."

    monkeypatch.setattr(cli, "run_queue", run_queue)
    cli.main([])
    cli.main(["--cap", "5"])
    cli.main(["--cap", "99"])
    cli.main(["CLM-1001", "CLM-1003"])
    assert calls == [
        (25, []),
        (5, []),
        (25, []),
        (2, ["CLM-1001", "CLM-1003"]),
    ]
    assert capsys.readouterr().out.splitlines() == ["Done."] * 4


def test_the_command_line_with_nothing_waiting(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def get(_: str) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr(cli, "get", get)
    cli.main([])
    assert capsys.readouterr().out == "No claims are waiting.\n"
