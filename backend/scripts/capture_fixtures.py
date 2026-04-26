"""Capture demo fixtures by running each investigation live and recording
every StepEvent (with timing) + the final InvestigationResult.

Output:
  demo_mode/fixtures/<scenario_id>/events.json   — list of StepEvent dicts
  demo_mode/fixtures/<scenario_id>/timing.json   — list of inter-event sleeps (s)
  demo_mode/fixtures/<scenario_id>/result.json   — final InvestigationResult
  demo_mode/scenarios.json                       — index used by the UI

Run:  cd backend && uv run python scripts/capture_fixtures.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

from lighthouse.investigations import blast_radius, onboard_me, why_did_this_change
from lighthouse.llm import LLMClient
from lighthouse.models import StepEvent
from lighthouse.om_client import OMClient


REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "demo_mode" / "fixtures"
SCENARIOS = REPO / "demo_mode" / "scenarios.json"


SCENARIOS_TO_CAPTURE: list[dict[str, Any]] = [
    {
        "id": "why_change_customer_metrics",
        "type": "why-change",
        "title": "Why did customer_metrics drift?",
        "caption": (
            "Walking lineage upstream from a Tier-1 customer-metric mart "
            "table, scoring each hop by recency × DQ severity × 1/hop."
        ),
        "entity_fqn": "acme_nexus_analytics.ANALYTICS.METRICS.customer_metrics",
        "runner": why_did_this_change.run,
    },
    {
        "id": "blast_radius_fact_orders",
        "type": "blast-radius",
        "title": "What breaks if I change fact_orders?",
        "caption": (
            "Walking lineage downstream from the orders fact table, "
            "classifying impacted entities and grouping by owner."
        ),
        "entity_fqn": "acme_nexus_analytics.ANALYTICS.MARTS.fact_orders",
        "runner": blast_radius.run,
    },
    {
        "id": "onboard_me_analytics",
        "type": "onboard",
        "title": "Onboard me to the ANALYTICS domain",
        "caption": (
            "Discovering and ranking the top tables in the analytics "
            "database, with footnoted citations to the live sandbox."
        ),
        "entity_fqn": "acme_nexus_analytics.ANALYTICS",
        "runner": onboard_me.run,
    },
]


async def capture_one(scn: dict[str, Any]) -> None:
    out_dir = FIXTURES / scn["id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"\n==> {scn['id']}  ({scn['title']})")

    events: list[dict[str, Any]] = []
    timings: list[float] = []
    last_t = time.monotonic()

    async def on_step(ev: StepEvent) -> None:
        nonlocal last_t
        now = time.monotonic()
        timings.append(round(now - last_t, 3))
        last_t = now
        events.append(ev.model_dump(mode="json"))
        print(f"   [{ev.status:>5}] {ev.step_id:<12} {ev.title}")

    async with OMClient() as om:
        llm = LLMClient()
        result = await scn["runner"](scn["entity_fqn"], on_step, om, llm)

    (out_dir / "events.json").write_text(json.dumps(events, indent=2, default=str))
    (out_dir / "timing.json").write_text(json.dumps(timings))
    (out_dir / "result.json").write_text(result.model_dump_json(indent=2))
    print(f"   wrote {len(events)} events ({sum(timings):.1f}s) + result.json to {out_dir}")


def update_index() -> None:
    entries = []
    for scn in SCENARIOS_TO_CAPTURE:
        entries.append(
            {
                "id": scn["id"],
                "type": scn["type"],
                "title": scn["title"],
                "caption": scn["caption"],
                "entity_fqn": scn["entity_fqn"],
                "fixture_path": str((FIXTURES / scn["id"]).relative_to(REPO)),
            }
        )
    SCENARIOS.parent.mkdir(parents=True, exist_ok=True)
    SCENARIOS.write_text(json.dumps(entries, indent=2))
    print(f"\n==> Wrote {SCENARIOS.relative_to(REPO)}")


async def main() -> int:
    for scn in SCENARIOS_TO_CAPTURE:
        try:
            await capture_one(scn)
        except Exception as exc:  # noqa: BLE001
            print(f"   FAILED: {exc!r}")
            return 1
    update_index()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
