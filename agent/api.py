"""The agents' client for the UnderCover API."""

import json
from typing import Any

import httpx

API_URL = "http://localhost:8000/api/v1"


def backend() -> httpx.Client:
    """Return a client for the UnderCover API."""
    return httpx.Client(base_url=API_URL, timeout=30)


def answer(response: httpx.Response) -> Any:
    """Return a response's JSON, or the backend's reason for refusing the request."""
    if response.is_client_error:
        return f"Refused: {response.json()['detail']}"
    response.raise_for_status()
    return response.json()


def get(path: str) -> Any:
    """Read from the UnderCover API."""
    with backend() as client:
        return answer(client.get(path))


def post(path: str, body: dict[str, Any]) -> Any:
    """Send a change to the UnderCover API."""
    with backend() as client:
        return answer(client.post(path, json=body))


def text(result: Any) -> str:
    """Hand the model a result as text, so an empty list still reads as an answer."""
    return result if isinstance(result, str) else json.dumps(result)
