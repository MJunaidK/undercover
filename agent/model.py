"""The model, and the retries around every model call and tool call."""

import os
from typing import Any

from dotenv import load_dotenv
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelRetryMiddleware,
    ToolRetryMiddleware,
)
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
MAX_RETRIES = 2
RETRY_DELAY = 1.0


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def tool_error(exc: Exception) -> str:
    """Say what went wrong with a tool call, in the form the dashboard flags."""
    return f"Error {type(exc).__name__}: {exc}"


def retries(
    tools: list[BaseTool | str] | None = None,
) -> list[AgentMiddleware[Any, Any, Any]]:
    """Retry a model call that fails, and a tool call that raises.

    A model call that still fails raises, so the claim shows the real error. A tool
    call that still fails goes back to the model as text. Only the named tools are
    retried, or every tool when none are named.
    """
    return [
        ModelRetryMiddleware(
            max_retries=MAX_RETRIES, initial_delay=RETRY_DELAY, on_failure="error"
        ),
        ToolRetryMiddleware(
            max_retries=MAX_RETRIES,
            tools=tools,
            initial_delay=RETRY_DELAY,
            on_failure=tool_error,
        ),
    ]
