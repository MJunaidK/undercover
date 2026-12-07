"""Stub models that give scripted replies in place of a real model."""

import itertools
from collections.abc import Iterator
from typing import Any

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

REASON = "The loss is covered and the documents support it."
SECTION = "Section 3, Trip Delay"


class StubModel(GenericFakeChatModel):
    """Replies with the messages it is given, and keeps what it was sent."""

    seen: list[list[BaseMessage]] = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(messages)
        return super()._generate(messages, *args, **kwargs)


class BrokenModel(StubModel):
    def _generate(self, messages, *args, **kwargs):
        raise RuntimeError("model unavailable")


class Flaky(StubModel):
    """Raises on its first calls, then replies as scripted."""

    failures: int = 1

    def _generate(self, messages, *args, **kwargs):
        if self.failures > 0:
            self.failures -= 1
            raise RuntimeError("provider timeout")
        return super()._generate(messages, *args, **kwargs)


class Decliner(StubModel):
    """Reads a claim and declines it, and raises on the claim in broken_on.

    It raises on the call after the claim is read, as many times as breaks says. A
    claim attempt makes three calls before it gives up, so a break of 3 fails one
    attempt and 100 fails every attempt.
    """

    broken_on: str = ""
    breaks: int = 100

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(messages)
        last = messages[-1]
        claim_id = messages[1].text.rstrip(".").split()[-1]
        if not isinstance(last, ToolMessage):
            return result(use(call("get_claim", claim_id=claim_id)))
        if last.name == "decide_claim":
            return result(AIMessage(content="Done."))
        if claim_id == self.broken_on and self.breaks > 0:
            self.breaks -= 1
            raise RuntimeError("model unavailable")
        return result(
            use(
                call(
                    "decide_claim",
                    claim_id=claim_id,
                    outcome="decline",
                    payout=0,
                    reason=REASON,
                    policy_section=SECTION,
                )
            )
        )


def result(message: AIMessage) -> ChatResult:
    return ChatResult(generations=[ChatGeneration(message=message)])


ids = itertools.count(1)


def call(name: str, **args: Any) -> dict[str, Any]:
    return {"name": name, "args": args, "id": f"call-{next(ids)}"}


def use(*calls: dict[str, Any]) -> AIMessage:
    return AIMessage(content="", tool_calls=list(calls))


def say(text: str) -> AIMessage:
    return AIMessage(content=text)


def stub(*replies: AIMessage) -> StubModel:
    return StubModel(messages=iter(replies), seen=[])


def forever() -> StubModel:
    """A model that calls a tool every turn and never decides."""

    def replies() -> Iterator[AIMessage]:
        while True:
            yield use(call("get_policy_wording"))

    return StubModel(messages=replies(), seen=[])


def decide(claim_id: str, outcome: str, payout: float) -> AIMessage:
    return use(
        call(
            "decide_claim",
            claim_id=claim_id,
            outcome=outcome,
            payout=payout,
            reason=REASON,
            policy_section=SECTION,
        )
    )
