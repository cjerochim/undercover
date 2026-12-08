"""The UnderCover backend."""

import json
import re
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field, model_validator

from backend import db
from backend.seed import DATA, load, seed

Status = Literal[
    "waiting", "in_progress", "waiting_for_sign_off", "decided", "needs_handler"
]
Outcome = Literal["approve", "decline", "refer"]
DocumentName = Literal["policy_wording", "claims_manual"]
TodoStatus = Literal["pending", "in_progress", "done", "left_for_handler"]

APPROVAL_LIMIT: float = load("company.json")["payout_approval_limit"]
INSTRUCTIONS = Path(__file__).parent / "instructions"
RUN = "SELECT run_id, cap, status, summary, todos, started_at, finished_at FROM runs"
DECISION = (
    "SELECT outcome, payout, reasons, policy_section, decided_at"
    " FROM decisions WHERE claim_id = ?"
)
PAYMENT = "SELECT amount, signed_off_by, paid_at FROM payments WHERE claim_id = ?"


class Item(BaseModel):
    description: str
    category: str
    amount: float


class Document(BaseModel):
    name: str
    type: str
    content: str


class NewDecision(BaseModel):
    outcome: Outcome
    payout: float = Field(ge=0)
    reasons: str = Field(min_length=1)
    policy_section: str = Field(min_length=1)

    @model_validator(mode="after")
    def payout_only_on_approval(self) -> Self:
        """Only an approval pays out."""
        if self.outcome != "approve" and self.payout > 0:
            raise ValueError("Only an approval has a payout")
        return self


class Decision(NewDecision):
    decided_at: str


class NewPayment(BaseModel):
    amount: float = Field(gt=0)


class Payment(NewPayment):
    signed_off_by: str | None
    paid_at: str


class SignOff(BaseModel):
    handler_id: str


class NewStep(BaseModel):
    thread_id: str
    kind: Literal["tool_call", "tool_result", "reply", "error"]
    name: str
    content: str


class Step(NewStep):
    step_id: int
    recorded_at: str


class ClaimState(BaseModel):
    claim_id: str
    status: Status
    decision: Decision | None
    payment: Payment | None


class Claim(ClaimState):
    policy_id: str
    customer_id: str
    customer_name: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: float
    documents: list[Document]


class ClaimSummary(BaseModel):
    claim_id: str
    summary: str
    claim_type: str
    customer_name: str
    plan: str
    amount_claimed: float
    submitted_on: str
    status: Status
    outcome: Outcome | None
    payout: float | None


class Plan(BaseModel):
    plan: str
    name: str
    trip_cancellation_max: float
    trip_delay_waiting_hours: int
    trip_delay_max: float
    baggage_delay_waiting_hours: int
    baggage_delay_max: float
    baggage_max: float
    per_item_limit: float
    passport_max: float
    emergency_medical_max: float
    deductible: float


class AddOn(BaseModel):
    add_on: str
    name: str
    effect: str
    electronics_per_item_limit: float | None = None


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    plan: Plan
    add_ons: list[AddOn]
    purchased_on: str
    sold_through: str
    trip: Trip
    travelers: list[str]
    status: str


class PreviousClaim(BaseModel):
    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: float


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str
    can_approve_over_limit: bool


class Text(BaseModel):
    text: str


class Section(BaseModel):
    number: int
    title: str
    text: str


class SectionTitle(BaseModel):
    number: int
    title: str


class Instructions(BaseModel):
    queue: str
    claim: str


class NewRun(BaseModel):
    cap: int = Field(gt=0)


class Todo(BaseModel):
    content: str = Field(min_length=1)
    status: TodoStatus


class Todos(BaseModel):
    todos: list[Todo]


class Summary(BaseModel):
    summary: str = Field(min_length=1)


class Run(BaseModel):
    run_id: int
    cap: int
    status: Literal["running", "finished", "stopped"]
    summary: str
    todos: list[Todo]
    started_at: str
    finished_at: str | None


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database the first time the backend starts."""
    if not db.path().exists():
        seed()
    yield


def database() -> Iterator[sqlite3.Connection]:
    """Give each request its own connection."""
    with db.connect() as connection:
        yield connection


Db = Annotated[sqlite3.Connection, Depends(database)]

app = FastAPI(title="UnderCover", lifespan=lifespan)
api = APIRouter(prefix="/api/v1")


def record(connection: sqlite3.Connection, query: str, key: str) -> dict[str, Any]:
    """Return the JSON record a query finds by its key, or raise a 404."""
    found = connection.execute(query, (key,)).fetchone()
    if found is None:
        raise HTTPException(404, f"{key} not found")
    return json.loads(found["data"])


def money(amount: float) -> str:
    """Format an amount in US dollars, such as $1,250.00."""
    return f"${amount:,.2f}"


def now() -> str:
    """Return the time now in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def status_of(connection: sqlite3.Connection, claim_id: str) -> Status:
    """Return a claim's status, or raise a 404."""
    found = connection.execute(
        "SELECT status FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if found is None:
        raise HTTPException(404, f"{claim_id} not found")
    return found["status"]


def decision_of(connection: sqlite3.Connection, claim_id: str) -> Decision | None:
    """Return a claim's decision, if it has one."""
    found = connection.execute(DECISION, (claim_id,)).fetchone()
    return Decision.model_validate(dict(found)) if found else None


def payment_of(connection: sqlite3.Connection, claim_id: str) -> Payment | None:
    """Return a claim's payment, if it has one."""
    found = connection.execute(PAYMENT, (claim_id,)).fetchone()
    return Payment.model_validate(dict(found)) if found else None


def claim_state(connection: sqlite3.Connection, claim_id: str) -> ClaimState:
    """Return where a claim stands, with its decision and payment."""
    return ClaimState(
        claim_id=claim_id,
        status=status_of(connection, claim_id),
        decision=decision_of(connection, claim_id),
        payment=payment_of(connection, claim_id),
    )


def moved(connection: sqlite3.Connection, claim_id: str, action: str) -> bool:
    """Move a claim along the workflow if its status allows, in one statement."""
    needs, leaves = db.MOVES[action]
    return (
        connection.execute(
            "UPDATE claims SET status = ? WHERE claim_id = ?"
            " AND status IN (SELECT value FROM json_each(?))",
            (leaves, claim_id, json.dumps(sorted(needs))),
        ).rowcount
        > 0
    )


def refusal(
    connection: sqlite3.Connection, claim_id: str, action: str
) -> HTTPException:
    """Explain why a claim can't make a move."""
    needs, _ = db.MOVES[action]
    status = db.STATUS_WORDS[status_of(connection, claim_id)]
    allowed = " or ".join(db.STATUS_WORDS[s] for s in sorted(needs))
    return HTTPException(
        409, f"{claim_id} is {status}; to {action} it must be {allowed}"
    )


def move(connection: sqlite3.Connection, claim_id: str, action: str) -> None:
    """Move a claim along the workflow, or raise a 409 if it can't make the move."""
    if not moved(connection, claim_id, action):
        raise refusal(connection, claim_id, action)


def sections(document: DocumentName) -> list[Section]:
    """Split a document into its numbered sections, each with its heading."""
    text = (DATA / f"{document}.md").read_text(encoding="utf-8")
    return [
        Section(number=int(number), title=title, text=f"## {heading}".strip())
        for heading, number, title in re.findall(
            r"^## ((\d+)\. (.+?)\n.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL
        )
    ]


def run_of(connection: sqlite3.Connection, run_id: int) -> Run:
    """Return a run with its to-do list, or raise a 404."""
    found = connection.execute(f"{RUN} WHERE run_id = ?", (run_id,)).fetchone()
    if found is None:
        raise HTTPException(404, f"Run {run_id} not found")
    return Run.model_validate({**dict(found), "todos": json.loads(found["todos"])})


def pay(
    connection: sqlite3.Connection, claim_id: str, amount: float, handler: str | None
) -> Payment:
    """Record a claim's one payment and return the payment on record."""
    connection.execute(
        "INSERT INTO payments VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING",
        (claim_id, amount, handler, now()),
    )
    return Payment.model_validate(
        dict(connection.execute(PAYMENT, (claim_id,)).fetchone())
    )


@api.get("/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@api.get("/claims", operation_id="list_claims")
def list_claims(connection: Db) -> list[ClaimSummary]:
    """List the claims queue with where each claim stands."""
    rows = connection.execute(
        "SELECT c.claim_id, c.status,"
        " json_extract(c.data, '$.summary') AS summary,"
        " json_extract(c.data, '$.claim_type') AS claim_type,"
        " json_extract(c.data, '$.amount_claimed') AS amount_claimed,"
        " json_extract(c.data, '$.submitted_on') AS submitted_on,"
        " json_extract(cu.data, '$.name') AS customer_name,"
        " json_extract(p.data, '$.plan') AS plan,"
        " d.outcome, d.payout"
        " FROM claims c"
        " JOIN customers cu USING (customer_id)"
        " JOIN policies p USING (policy_id)"
        " LEFT JOIN decisions d USING (claim_id)"
        " ORDER BY c.claim_id"
    ).fetchall()
    return [ClaimSummary.model_validate(dict(row)) for row in rows]


@api.get("/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, connection: Db) -> Claim:
    """Get a claim in full, with its decision and payment."""
    claim = record(connection, "SELECT data FROM claims WHERE claim_id = ?", claim_id)
    customer = record(
        connection,
        "SELECT data FROM customers WHERE customer_id = ?",
        claim["customer_id"],
    )
    return Claim.model_validate(
        {
            **claim,
            **claim_state(connection, claim_id).model_dump(),
            "customer_name": customer["name"],
        }
    )


@api.get("/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, connection: Db) -> Policy:
    """Get a policy with its plan's limits and its add-ons."""
    policy = record(
        connection, "SELECT data FROM policies WHERE policy_id = ?", policy_id
    )
    plan = record(connection, "SELECT data FROM plans WHERE plan = ?", policy["plan"])
    add_ons = [
        record(connection, "SELECT data FROM add_ons WHERE add_on = ?", add_on)
        for add_on in policy["add_ons"]
    ]
    return Policy.model_validate({**policy, "plan": plan, "add_ons": add_ons})


@api.get("/customers/{customer_id}/claims", operation_id="get_claim_history")
def get_claim_history(customer_id: str, connection: Db) -> list[PreviousClaim]:
    """Get a customer's earlier claims, without their contact details."""
    customer = record(
        connection, "SELECT data FROM customers WHERE customer_id = ?", customer_id
    )
    return [PreviousClaim.model_validate(c) for c in customer["previous_claims"]]


@api.get("/documents/{document}", operation_id="list_sections")
def list_sections(document: DocumentName) -> list[SectionTitle]:
    """List the numbered sections of the policy wording or the claims manual."""
    return [SectionTitle(number=s.number, title=s.title) for s in sections(document)]


@api.get("/documents/{document}/sections/{number}", operation_id="read_section")
def read_section(document: DocumentName, number: int) -> Section:
    """Read one section of the policy wording or the claims manual."""
    found = [s for s in sections(document) if s.number == number]
    if not found:
        raise HTTPException(404, f"Section {number} of {document} not found")
    return found[0]


@api.get("/agent/instructions", operation_id="get_agent_instructions")
def get_agent_instructions() -> Instructions:
    """Get the instructions for running the queue and for working a claim."""
    return Instructions(
        queue=(INSTRUCTIONS / "queue.md").read_text(encoding="utf-8"),
        claim=(INSTRUCTIONS / "claim.md").read_text(encoding="utf-8"),
    )


@api.get("/handlers", operation_id="list_handlers")
def list_handlers(connection: Db) -> list[Handler]:
    """List the claims handlers."""
    rows = connection.execute("SELECT data FROM handlers ORDER BY handler_id")
    return [Handler.model_validate_json(row["data"]) for row in rows]


@api.post("/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, connection: Db) -> ClaimState:
    """Mark a claim as in progress while the agent works on it."""
    move(connection, claim_id, "start")
    return claim_state(connection, claim_id)


@api.post("/claims/{claim_id}/release", operation_id="release_claim")
def release_claim(claim_id: str, connection: Db) -> ClaimState:
    """Put back a claim that failed; at its second failure it's left for a handler."""
    status_of(connection, claim_id)
    failures = connection.execute(
        "UPDATE claims SET failures = failures + 1"
        " WHERE claim_id = ? AND status = 'in_progress' RETURNING failures",
        (claim_id,),
    ).fetchone()
    last = failures is not None and failures["failures"] >= db.MAX_ATTEMPTS
    move(connection, claim_id, "hand over" if last else "release")
    return claim_state(connection, claim_id)


@api.post("/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, step: NewStep, connection: Db) -> Step:
    """Record one step the agent took on a claim."""
    status_of(connection, claim_id)
    recorded_at = now()
    cursor = connection.execute(
        "INSERT INTO steps (claim_id, thread_id, kind, name, content, recorded_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (claim_id, step.thread_id, step.kind, step.name, step.content, recorded_at),
    )
    return Step(
        **step.model_dump(), step_id=cursor.lastrowid or 0, recorded_at=recorded_at
    )


@api.get("/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, connection: Db) -> list[Step]:
    """List the steps the agent took on a claim, in order."""
    status_of(connection, claim_id)
    rows = connection.execute(
        "SELECT step_id, thread_id, kind, name, content, recorded_at"
        " FROM steps WHERE claim_id = ? ORDER BY step_id",
        (claim_id,),
    )
    return [Step.model_validate(dict(row)) for row in rows]


@api.post("/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, decision: NewDecision, connection: Db) -> ClaimState:
    """Record the decision on a claim; an approval over the limit waits for sign-off."""
    over_limit = decision.outcome == "approve" and decision.payout > APPROVAL_LIMIT
    action = "approve over the limit" if over_limit else "decide"
    if moved(connection, claim_id, action):
        connection.execute(
            "INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
            (
                claim_id,
                decision.outcome,
                decision.payout,
                decision.reasons,
                decision.policy_section,
                now(),
            ),
        )
    recorded = decision_of(connection, claim_id)
    if recorded is None:
        raise refusal(connection, claim_id, action)
    if NewDecision.model_validate(recorded.model_dump()) != decision:
        raise HTTPException(
            409,
            f"{claim_id} already has a different decision:"
            f" {recorded.outcome} {money(recorded.payout)}",
        )
    return claim_state(connection, claim_id)


@api.post("/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: NewPayment, connection: Db) -> Payment:
    """Pay an approved claim; a payout over the limit waits for a handler's sign-off."""
    status_of(connection, claim_id)
    decision = decision_of(connection, claim_id)
    if decision is None or decision.outcome != "approve":
        raise HTTPException(409, f"{claim_id} isn't approved, so it can't be paid")
    if payment.amount != decision.payout:
        raise HTTPException(
            409,
            f"A payment of {money(payment.amount)} doesn't match"
            f" the approved payout of {money(decision.payout)}",
        )
    paid = payment_of(connection, claim_id)
    if paid:
        return paid
    if payment.amount > APPROVAL_LIMIT:
        raise HTTPException(
            409,
            f"A payout over {money(APPROVAL_LIMIT)} waits for a handler's sign-off",
        )
    return pay(connection, claim_id, payment.amount, None)


@api.post("/claims/{claim_id}/sign-off", operation_id="sign_off")
def sign_off(claim_id: str, signer: SignOff, connection: Db) -> ClaimState:
    """Sign off a payout over the limit as a handler, which pays it."""
    handler = Handler.model_validate(
        record(
            connection,
            "SELECT data FROM handlers WHERE handler_id = ?",
            signer.handler_id,
        )
    )
    if not handler.can_approve_over_limit:
        raise HTTPException(403, f"{handler.name} can't sign off payouts")
    paid = payment_of(connection, claim_id)
    if paid is None:
        move(connection, claim_id, "sign off")
        payout = connection.execute(DECISION, (claim_id,)).fetchone()["payout"]
        paid = pay(connection, claim_id, payout, handler.handler_id)
    if paid.signed_off_by != handler.handler_id:
        raise HTTPException(409, f"{claim_id} is already paid")
    return claim_state(connection, claim_id)


@api.post("/runs", operation_id="start_run")
def start_run(new: NewRun, connection: Db) -> Run:
    """Start a run of the queue, clearing up after any run that never finished."""
    stopped = connection.execute(
        "UPDATE runs SET status = 'stopped', finished_at = ? WHERE status = 'running'",
        (now(),),
    )
    if stopped.rowcount:
        connection.execute(
            "UPDATE claims SET status = 'waiting' WHERE status = 'in_progress'"
        )
    cursor = connection.execute(
        "INSERT INTO runs (cap, status, summary, todos, started_at)"
        " VALUES (?, 'running', '', '[]', ?)",
        (new.cap, now()),
    )
    return run_of(connection, cursor.lastrowid or 0)


@api.get("/runs/latest", operation_id="get_latest_run")
def get_latest_run(connection: Db) -> Run | None:
    """Get the latest run of the queue with its to-do list, if there's been one."""
    found = connection.execute("SELECT MAX(run_id) AS run_id FROM runs").fetchone()
    return run_of(connection, found["run_id"]) if found["run_id"] else None


@api.post("/runs/{run_id}/todos", operation_id="record_todos")
def record_todos(run_id: int, todos: Todos, connection: Db) -> Run:
    """Replace a run's to-do list."""
    run_of(connection, run_id)
    connection.execute(
        "UPDATE runs SET todos = ? WHERE run_id = ?",
        (json.dumps([t.model_dump() for t in todos.todos]), run_id),
    )
    return run_of(connection, run_id)


@api.post("/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, summary: Summary, connection: Db) -> Run:
    """Finish a run with a short summary for the handlers."""
    if run_of(connection, run_id).status != "running":
        raise HTTPException(409, f"Run {run_id} has already finished")
    connection.execute(
        "UPDATE runs SET status = 'finished', summary = ?, finished_at = ?"
        " WHERE run_id = ?",
        (summary.summary, now(), run_id),
    )
    return run_of(connection, run_id)


app.include_router(api)
