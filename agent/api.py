"""The client for the UnderCover backend."""

from functools import cache
from typing import Any

import httpx

BACKEND_URL = "http://localhost:8000"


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
