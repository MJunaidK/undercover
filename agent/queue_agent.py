"""The queue agent: works the waiting claims by handing each to a claim agent."""

import json
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool, tool
from langgraph.errors import GraphRecursionError

from agent.api import reply, request
from agent.claim import run
from agent.model import model, retries

BASE_STEPS = 10
STEPS_PER_CLAIM = 8
NAMED = 5


class Todo(TypedDict):
    task: str
    status: Literal["todo", "in_progress", "done", "left_for_handler"]


@dataclass
class QueueRun:
    """One run of the queue agent: its record, its cap and the claims it has worked."""

    run_id: int
    cap: int
    claim_llm: BaseChatModel | None = None
    worked: set[str] = field(default_factory=set)


def waiting_claims() -> list[dict[str, Any]]:
    """Return the claims waiting in the queue."""
    claims = request("GET", "/api/claims").json()
    return [claim for claim in claims if claim["status"] == "waiting"]


def missed(queue: QueueRun) -> list[str]:
    """Return the waiting claims the run still has to work.

    They are any claim worked in this run that is back in the queue, and any waiting
    claim at all while the run is under its cap.
    """
    room = len(queue.worked) < queue.cap
    return sorted(
        claim["claim_id"]
        for claim in waiting_claims()
        if room or claim["claim_id"] in queue.worked
    )


def step_limit(cap: int) -> int:
    """Return how many graph steps a run with this cap may take."""
    return BASE_STEPS + STEPS_PER_CLAIM * cap


def queue_tools(queue: QueueRun) -> list[BaseTool]:
    """Return the queue agent's tools, which act on one run."""

    @tool
    def list_waiting_claims() -> str:
        """List the waiting claims, and the cap and the claims this run has worked."""
        waiting = [
            {
                key: claim[key]
                for key in (
                    "claim_id",
                    "claim_type",
                    "amount_claimed",
                    "summary",
                    "failed_attempts",
                    "failure",
                )
            }
            for claim in waiting_claims()
        ]
        return json.dumps(
            {
                "cap": queue.cap,
                "worked_so_far": sorted(queue.worked),
                "waiting": waiting,
            }
        )

    @tool
    def write_todos(todos: list[Todo]) -> str:
        """Replace the to-do list the team watches. Send the whole list every time."""
        response = request("PUT", f"/api/runs/{queue.run_id}/todos", {"todos": todos})
        return "The to-do list is updated." if response.is_success else reply(response)

    @tool
    def work_claim(claim_id: str) -> str:
        """Hand one waiting claim to a claim agent and get back one line on how it went.

        Work claims one at a time.
        """
        response = request("GET", f"/api/claims/{claim_id}")
        if response.is_error:
            return reply(response)
        status = response.json()["status"]
        if status != "waiting":
            return f"{claim_id}: not started, it is {status}, not waiting"
        if claim_id not in queue.worked and len(queue.worked) >= queue.cap:
            return (
                f"Error: the cap of {queue.cap} claims is reached, "
                f"so {claim_id} was not started"
            )
        queue.worked.add(claim_id)
        return run(claim_id, f"{claim_id}-{uuid.uuid4().hex}", queue.claim_llm)

    @tool
    def finish_run(summary: str) -> str:
        """Finish the run with a short summary for the handlers.

        It refuses while a waiting claim is still within the cap.
        """
        missing = missed(queue)
        if missing:
            names = ", ".join(missing[:NAMED])
            if len(missing) > NAMED:
                names += f" and {len(missing) - NAMED} more"
            return (
                f"Error: not finished. These claims are still waiting within the cap "
                f"of {queue.cap}: {names}. Work them, then finish."
            )
        response = request(
            "POST", f"/api/runs/{queue.run_id}/finish", {"summary": summary}
        )
        return "The run is finished." if response.is_success else reply(response)

    return [list_waiting_claims, write_todos, work_claim, finish_run]


def stream(llm: BaseChatModel, queue: QueueRun, thread_id: str) -> None:
    """Run the queue agent, printing each claim's result line as it arrives."""
    instructions = request("GET", "/api/instructions/queue").text
    agent = create_agent(
        llm,
        tools=queue_tools(queue),
        system_prompt=instructions,
        middleware=retries(["list_waiting_claims", "write_todos", "finish_run"]),
    )
    task = f"Run the queue. You may work up to {queue.cap} claims."
    updates = agent.stream(
        {"messages": [{"role": "user", "content": task}]},
        config={
            "configurable": {"thread_id": thread_id},
            "recursion_limit": step_limit(queue.cap),
        },
        stream_mode="updates",
    )
    for update in updates:
        for node in update.values():
            for message in node["messages"]:
                if isinstance(message, ToolMessage) and message.name == "work_claim":
                    print(message.text, flush=True)


def close(queue: QueueRun, reason: str) -> None:
    """Close the run with a note on why it ended, unless the agent already did."""
    current = request("GET", "/api/runs/current").json()
    if current["finished_at"] is None:
        summary = (
            f"The run ended early: {reason}. It worked {len(queue.worked)} of "
            f"{queue.cap} claims, and {len(waiting_claims())} claims are still waiting."
        )
        request("POST", f"/api/runs/{queue.run_id}/finish", {"summary": summary})


def run_queue(
    cap: int,
    queue_llm: BaseChatModel | None = None,
    claim_llm: BaseChatModel | None = None,
) -> str:
    """Work the waiting claims, up to the cap, and return the summary for the handlers.

    A claim that fails never stops the run. A run that ends without the agent
    finishing it is closed here, with the reason.
    """
    llm = queue_llm or model()
    started = request("POST", "/api/runs", {"cap": cap}).json()
    queue = QueueRun(started["run_id"], cap, claim_llm)
    reason = "the run was interrupted"
    try:
        stream(llm, queue, f"run-{queue.run_id}-{uuid.uuid4().hex}")
        reason = "the agent stopped without finishing it"
    except GraphRecursionError:
        reason = f"the agent reached its limit of {step_limit(cap)} steps"
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"
    finally:
        close(queue, reason)
    return request("GET", "/api/runs/current").json()["summary"]
