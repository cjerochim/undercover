"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from pydantic import BaseModel

from backend import db
from backend.seed import DATA, seed

Status = Literal["waiting", "in_progress", "waiting_for_sign_off", "decided"]
Outcome = Literal["approve", "decline", "refer"]


class Item(BaseModel):
    description: str
    category: str
    amount: float


class Document(BaseModel):
    name: str
    type: str
    content: str


class Decision(BaseModel):
    outcome: Outcome
    payout: float
    reasons: str
    policy_section: str
    decided_at: str


class Payment(BaseModel):
    amount: float
    signed_off_by: str | None
    paid_at: str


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


def claim_state(connection: sqlite3.Connection, claim_id: str) -> ClaimState:
    """Return where a claim stands, with its decision and payment."""
    found = connection.execute(
        "SELECT status FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if found is None:
        raise HTTPException(404, f"{claim_id} not found")
    decision = connection.execute(
        "SELECT outcome, payout, reasons, policy_section, decided_at"
        " FROM decisions WHERE claim_id = ?",
        (claim_id,),
    ).fetchone()
    payment = connection.execute(
        "SELECT amount, signed_off_by, paid_at FROM payments WHERE claim_id = ?",
        (claim_id,),
    ).fetchone()
    return ClaimState(
        claim_id=claim_id,
        status=found["status"],
        decision=Decision.model_validate(dict(decision)) if decision else None,
        payment=Payment.model_validate(dict(payment)) if payment else None,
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


@api.get("/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> Text:
    """Get the policy wording that decisions follow."""
    return Text(text=(DATA / "policy_wording.md").read_text(encoding="utf-8"))


@api.get("/handlers", operation_id="list_handlers")
def list_handlers(connection: Db) -> list[Handler]:
    """List the claims handlers."""
    rows = connection.execute("SELECT data FROM handlers ORDER BY handler_id")
    return [Handler.model_validate_json(row["data"]) for row in rows]


app.include_router(api)
