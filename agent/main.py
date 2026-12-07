"""The UnderCover Agent."""

import json
import os
from functools import cache
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
STEP_LIMIT = 40


@cache
def backend() -> httpx.Client:
    """Return the client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def request(
    method: str, path: str, body: dict[str, Any] | None = None
) -> httpx.Response:
    """Call the backend and return the response, whatever its status."""
    return backend().request(method, path, json=body)


def reply(response: httpx.Response) -> str:
    """Return a response as text for the model, with errors spelled out."""
    if response.is_error:
        return f"Error {response.status_code}: {response.text}"
    return response.text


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
def get_policy_wording() -> str:
    """Get the policy wording, the contract that every decision follows."""
    return reply(request("GET", "/api/policy-wording"))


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
    get_policy_wording,
    decide_claim,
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
    agent = create_agent(llm, tools=TOOLS, system_prompt=instructions)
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
    if claim["failure"]:
        return f"{claim['claim_id']}: failed, {claim['failure']}"
    decision = claim["decision"]
    outcome = decision["outcome"]
    if outcome == "approve":
        outcome += f" ${decision['payout']:,.2f}"
    return f"{claim['claim_id']}: {outcome}, {claim['status']}"


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one waiting claim and return a one-line result.

    A run that does not finish its claim leaves it waiting, with the reason.
    """
    llm = llm or model()
    request("POST", f"/api/claims/{claim_id}/start").raise_for_status()
    error = None
    try:
        work(claim_id, thread_id, llm)
    except GraphRecursionError:
        error = f"The agent reached its limit of {STEP_LIMIT} steps without finishing"
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    claim = request("GET", f"/api/claims/{claim_id}").json()
    if claim["status"] == "in_progress":
        message = error or unfinished(claim)
        claim = request(
            "POST", f"/api/claims/{claim_id}/failure", {"message": message}
        ).json()
    return describe(claim)
