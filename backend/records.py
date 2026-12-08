"""Policies, claim history, handlers, documents and the agent's instructions."""

import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.db import Db, record
from backend.seed import DATA

DocumentName = Literal["policy_wording", "claims_manual"]

INSTRUCTIONS = Path(__file__).parent / "instructions"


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


def sections(document: DocumentName) -> list[Section]:
    """Split a document into its numbered sections, each with its heading."""
    text = (DATA / f"{document}.md").read_text(encoding="utf-8")
    return [
        Section(number=int(number), title=title, text=f"## {heading}".strip())
        for heading, number, title in re.findall(
            r"^## ((\d+)\. (.+?)\n.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL
        )
    ]


router = APIRouter()


@router.get("/policies/{policy_id}", operation_id="get_policy")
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


@router.get("/customers/{customer_id}/claims", operation_id="get_claim_history")
def get_claim_history(customer_id: str, connection: Db) -> list[PreviousClaim]:
    """Get a customer's earlier claims, without their contact details."""
    customer = record(
        connection, "SELECT data FROM customers WHERE customer_id = ?", customer_id
    )
    return [PreviousClaim.model_validate(c) for c in customer["previous_claims"]]


@router.get("/handlers", operation_id="list_handlers")
def list_handlers(connection: Db) -> list[Handler]:
    """List the claims handlers."""
    rows = connection.execute("SELECT data FROM handlers ORDER BY handler_id")
    return [Handler.model_validate_json(row["data"]) for row in rows]


@router.get("/documents/{document}", operation_id="list_sections")
def list_sections(document: DocumentName) -> list[SectionTitle]:
    """List the numbered sections of the policy wording or the claims manual."""
    return [SectionTitle(number=s.number, title=s.title) for s in sections(document)]


@router.get("/documents/{document}/sections/{number}", operation_id="read_section")
def read_section(document: DocumentName, number: int) -> Section:
    """Read one section of the policy wording or the claims manual."""
    found = [s for s in sections(document) if s.number == number]
    if not found:
        raise HTTPException(404, f"Section {number} of {document} not found")
    return found[0]


@router.get("/agent/instructions", operation_id="get_agent_instructions")
def get_agent_instructions() -> Instructions:
    """Get the instructions for running the queue and for working a claim."""
    return Instructions(
        queue=(INSTRUCTIONS / "queue.md").read_text(encoding="utf-8"),
        claim=(INSTRUCTIONS / "claim.md").read_text(encoding="utf-8"),
    )
