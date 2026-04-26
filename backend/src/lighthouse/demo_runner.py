"""Demo mode — replay captured fixtures with realistic timing.

Demo mode must work even with `OM_SANDBOX_TOKEN` invalid or unset.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import InvestigationResult, StepEvent


REPO = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO / "demo_mode" / "fixtures"
SCENARIOS_PATH = REPO / "demo_mode" / "scenarios.json"


def list_scenarios() -> list[dict[str, Any]]:
    if not SCENARIOS_PATH.exists():
        return []
    try:
        return json.loads(SCENARIOS_PATH.read_text())
    except json.JSONDecodeError:
        return []


def find_scenario(scenario_id: str) -> dict[str, Any] | None:
    for s in list_scenarios():
        if s.get("id") == scenario_id:
            return s
    return None


def fixture_path(scenario_id: str) -> Path:
    s = find_scenario(scenario_id)
    if s and s.get("fixture_path"):
        p = Path(s["fixture_path"])
        if not p.is_absolute():
            p = REPO / p
        return p
    return FIXTURE_ROOT / scenario_id


async def replay(
    scenario_id: str, *, speed: float = 1.0, min_gap: float = 0.25, max_gap: float = 1.6
) -> AsyncIterator[StepEvent]:
    """Yield each captured StepEvent honoring captured timing offsets.

    `speed` > 1 plays faster, `speed` < 1 plays slower.
    `min_gap` floors the gap so the trace doesn't flash too fast.
    `max_gap` caps it so a single slow LLM call doesn't stall the demo.
    """
    fp = fixture_path(scenario_id)
    timing_path = fp / "timing.json"
    events_path = fp / "events.json"
    if not events_path.exists():
        raise FileNotFoundError(f"No events.json in {fp}")
    events_raw = json.loads(events_path.read_text())
    timings: list[float] = []
    if timing_path.exists():
        timings = json.loads(timing_path.read_text())

    last_emit_ts = 0.0
    for i, ev_dict in enumerate(events_raw):
        # Pause between events according to recorded delta (or fallback)
        delta = float(timings[i]) if i < len(timings) else 0.6
        delta = min(max(delta, min_gap), max_gap) / max(0.1, speed)
        await asyncio.sleep(delta)
        ev = StepEvent.model_validate(ev_dict)
        # Re-stamp timestamp to "now" so the UI shows live-feeling times.
        ev = ev.model_copy(update={"timestamp": datetime.utcnow()})
        yield ev
        last_emit_ts = delta


def load_result(scenario_id: str) -> InvestigationResult:
    fp = fixture_path(scenario_id)
    rp = fp / "result.json"
    if not rp.exists():
        raise FileNotFoundError(f"No result.json in {fp}")
    return InvestigationResult.model_validate_json(rp.read_text())
