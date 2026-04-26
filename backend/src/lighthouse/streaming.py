"""SSE event helpers."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from .models import StepEvent


def step_to_sse(step: StepEvent) -> dict[str, Any]:
    """Convert a StepEvent to a sse-starlette message dict."""
    return {
        "event": "step",
        "id": step.step_id,
        "data": json.dumps(step.model_dump(mode="json")),
    }


def complete_event(investigation_id: str) -> dict[str, Any]:
    return {
        "event": "complete",
        "data": json.dumps({"investigation_id": investigation_id}),
    }


def error_event(message: str) -> dict[str, Any]:
    return {"event": "error", "data": json.dumps({"message": message})}


async def passthrough(stream: AsyncIterator[StepEvent]) -> AsyncIterator[dict[str, Any]]:
    async for ev in stream:
        yield step_to_sse(ev)
