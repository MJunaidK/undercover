"""The shapes the API accepts and returns."""

from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, Field, model_validator

Status = Literal[
    "waiting", "in_progress", "awaiting_signoff", "decided", "left_for_handler"
]
TodoStatus = Literal["todo", "in_progress", "done", "left_for_handler"]
Outcome = Literal["approve", "decline", "refer"]


def to_cents(amount: float) -> float:
    """Round a dollar amount to whole cents."""
    return round(amount, 2)


Money = Annotated[float, Field(ge=0), AfterValidator(to_cents)]
Text = Annotated[str, Field(min_length=1)]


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
    reason: str
    policy_section: str
    decided_at: str


class Payment(BaseModel):
    amount: float
    paid_at: str


class SignOff(BaseModel):
    handler_id: str
    handler_name: str
    signed_off_at: str


class Step(BaseModel):
    id: int
    at: str
    tool: str
    input: str
    output: str


class ClaimSummary(BaseModel):
    claim_id: str
    customer_id: str
    customer_name: str
    claim_type: str
    summary: str
    amount_claimed: float
    status: Status
    failure: str | None
    failed_attempts: int


class Claim(ClaimSummary):
    policy_id: str
    submitted_on: str
    incident_date: str
    incident_location: str
    story: str
    items: list[Item]
    documents: list[Document]
    decision: Decision | None
    payment: Payment | None
    sign_off: SignOff | None
    steps: list[Step]


class Todo(BaseModel):
    task: Text
    status: TodoStatus


class Run(BaseModel):
    run_id: int
    cap: int
    started_at: str
    finished_at: str | None
    todos: list[Todo]
    summary: str | None


class SectionRef(BaseModel):
    document: str
    document_title: str
    number: str
    title: str


class SectionText(SectionRef):
    text: str


class SectionHit(SectionRef):
    excerpt: str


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


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    plan: Plan
    add_ons: list[str]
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


class Customer(BaseModel):
    customer_id: str
    name: str
    customer_since: str
    previous_claims: list[PreviousClaim]


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str


class StepInput(BaseModel):
    tool: Text
    input: str
    output: str


class DecisionInput(BaseModel):
    outcome: Outcome
    payout: Money
    reason: Text
    policy_section: Text

    @model_validator(mode="after")
    def payout_matches_outcome(self) -> Self:
        if (self.outcome == "approve") != (self.payout > 0):
            raise ValueError(
                "An approval needs a payout above 0; a decline or referral needs 0"
            )
        return self


class PaymentInput(BaseModel):
    amount: Money


class SignOffInput(BaseModel):
    handler_id: Text


class FailureInput(BaseModel):
    message: Text


class RunInput(BaseModel):
    cap: Annotated[int, Field(ge=1)]


class TodosInput(BaseModel):
    todos: list[Todo]


class SummaryInput(BaseModel):
    summary: Text
