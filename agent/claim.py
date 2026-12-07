"""The claim agent: works one claim from a clean start."""

import json
from typing import Any, Literal
from urllib.parse import urlencode

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.errors import GraphRecursionError

from agent.api import reply, request
from agent.model import model, retries

STEP_LIMIT = 60

Document = Literal["policy_wording", "claims_manual"]


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim: its story, the items claimed, the documents and its status."""
    response = request("GET", f"/api/claims/{claim_id}")
    if response.is_error:
        return reply(response)
    claim = response.json()
    del claim["steps"]
    return json.dumps(claim)


@tool
def get_policy(policy_id: str) -> str:
    """Get a policy: its plan and limits, add-ons, covered trip and travelers."""
    return reply(request("GET", f"/api/policies/{policy_id}"))


@tool
def get_customer(customer_id: str) -> str:
    """Get a customer and the history of their earlier claims."""
    return reply(request("GET", f"/api/customers/{customer_id}"))


@tool
def list_sections(document: Document) -> str:
    """List the numbered sections of the policy wording or the claims manual."""
    response = request("GET", f"/api/documents/{document}/sections")
    if response.is_error:
        return reply(response)
    return "\n".join(
        f"[{s['document']} {s['number']}] {s['title']}" for s in response.json()
    )


@tool
def search_documents(query: str) -> str:
    """Search both documents by keyword and list the sections that match best."""
    response = request("GET", f"/api/documents/search?{urlencode({'query': query})}")
    if response.is_error:
        return reply(response)
    hits = response.json()
    if not hits:
        return "No section matches. Try other words, or list a document's sections."
    return "\n".join(
        f"[{h['document']} {h['number']}] {h['title']}: {h['excerpt']}" for h in hits
    )


@tool
def read_section(document: Document, section: str) -> str:
    """Read one section of the policy wording or the claims manual in full."""
    response = request("GET", f"/api/documents/{document}/sections/{section}")
    if response.is_error:
        return reply(response)
    found = response.json()
    heading = f"{found['document_title']}, section {found['number']}: {found['title']}"
    return f"{heading}\n\n{found['text']}"


@tool
def decide_claim(
    claim_id: str,
    outcome: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record the decision on a claim.

    The payout is the dollar amount for an approval and 0 for a decline or a referral.
    The reason is two or three sentences. The policy section names the relevant section.
    """
    body = {
        "outcome": outcome,
        "payout": payout,
        "reason": reason,
        "policy_section": policy_section,
    }
    return reply(request("POST", f"/api/claims/{claim_id}/decision", body))


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim the amount of its payout, in dollars."""
    return reply(request("POST", f"/api/claims/{claim_id}/payment", {"amount": amount}))


TOOLS = [
    get_claim,
    get_policy,
    get_customer,
    list_sections,
    search_documents,
    read_section,
    decide_claim,
    pay_claim,
]


def record(
    claim_id: str, message: AnyMessage, calls: dict[str, dict[str, Any]]
) -> None:
    """Keep a tool call the model made, and record a step when its result arrives."""
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            calls[str(call["id"])] = {"name": call["name"], "args": call["args"]}
    elif isinstance(message, ToolMessage):
        call = calls[message.tool_call_id]
        step = {
            "tool": call["name"],
            "input": json.dumps(call["args"]),
            "output": message.text,
        }
        request("POST", f"/api/claims/{claim_id}/steps", step).raise_for_status()


def work(claim_id: str, thread_id: str, llm: BaseChatModel) -> None:
    """Run the agent on a claim, recording each tool call as a step."""
    instructions = request("GET", "/api/instructions/claim").text
    agent = create_agent(
        llm, tools=TOOLS, system_prompt=instructions, middleware=retries()
    )
    calls: dict[str, dict[str, Any]] = {}
    updates = agent.stream(
        {"messages": [{"role": "user", "content": f"Work claim {claim_id}."}]},
        config={
            "configurable": {"thread_id": thread_id},
            "recursion_limit": STEP_LIMIT,
        },
        stream_mode="updates",
    )
    for update in updates:
        for node in update.values():
            for message in node["messages"]:
                record(claim_id, message, calls)


def unfinished(claim: dict[str, Any]) -> str:
    """Say why a run that ended with its claim still in progress did not finish."""
    decision = claim["decision"]
    if decision is None:
        return "The agent ended without recording a decision"
    return f"The agent approved ${decision['payout']:,.2f} but the payment was not made"


def describe(claim: dict[str, Any]) -> str:
    """Return a one-line result for a claim."""
    claim_id = claim["claim_id"]
    if claim["failure"]:
        fate = (
            "left for a handler"
            if claim["status"] == "left_for_handler"
            else "back in the queue"
        )
        return (
            f"{claim_id}: failed (attempt {claim['failed_attempts']}), "
            f"{fate}: {claim['failure']}"
        )
    decision = claim["decision"]
    outcome = decision["outcome"]
    if outcome == "approve":
        outcome += f" ${decision['payout']:,.2f}"
    return f"{claim_id}: {outcome}, {claim['status']}"


def settle(claim_id: str, error: str | None) -> dict[str, Any]:
    """Return the claim, first failing it if the run left it in progress."""
    claim = request("GET", f"/api/claims/{claim_id}").json()
    if claim["status"] == "in_progress":
        message = error or unfinished(claim)
        claim = request(
            "POST", f"/api/claims/{claim_id}/failure", {"message": message}
        ).json()
    return claim


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one waiting claim and return a one-line result.

    A run that does not finish its claim returns it to the queue with the reason, or
    leaves it for a handler the second time. A claim that cannot be started is not
    touched.
    """
    llm = llm or model()
    started = request("POST", f"/api/claims/{claim_id}/start")
    if started.is_error:
        return f"{claim_id}: not started, {reply(started)}"
    error: str | None = "The run was interrupted"
    try:
        work(claim_id, thread_id, llm)
        error = None
    except GraphRecursionError:
        error = f"The agent reached its limit of {STEP_LIMIT} steps without finishing"
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    finally:
        claim = settle(claim_id, error)
    return describe(claim)
