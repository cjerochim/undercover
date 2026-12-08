"""Claims and their workflow: the queue, steps, decisions, payments and sign-off."""

import sqlite3
from typing import Literal, Self

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from backend import db
from backend.db import Db, Status, money, move, moved, now, record, refusal, status_of
from backend.records import Handler
from backend.seed import load

Outcome = Literal["approve", "decline", "refer"]

APPROVAL_LIMIT: float = load("company.json")["payout_approval_limit"]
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


router = APIRouter()


@router.get("/claims", operation_id="list_claims")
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


@router.get("/claims/{claim_id}", operation_id="get_claim")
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


@router.post("/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, connection: Db) -> ClaimState:
    """Mark a claim as in progress while the agent works on it."""
    move(connection, claim_id, "start")
    return claim_state(connection, claim_id)


@router.post("/claims/{claim_id}/release", operation_id="release_claim")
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


@router.post("/claims/{claim_id}/steps", operation_id="record_step")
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


@router.get("/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, connection: Db) -> list[Step]:
    """List the steps the agent took on a claim, in order."""
    status_of(connection, claim_id)
    rows = connection.execute(
        "SELECT step_id, thread_id, kind, name, content, recorded_at"
        " FROM steps WHERE claim_id = ? ORDER BY step_id",
        (claim_id,),
    )
    return [Step.model_validate(dict(row)) for row in rows]


@router.post("/claims/{claim_id}/decision", operation_id="record_decision")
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


@router.post("/claims/{claim_id}/payment", operation_id="pay_claim")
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


@router.post("/claims/{claim_id}/sign-off", operation_id="sign_off")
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
