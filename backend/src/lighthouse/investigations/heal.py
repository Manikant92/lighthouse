"""Suggest catalog-level remediation actions ("heal actions") for a why-change
investigation.

A heal action is a *suggestion* — it's never auto-executed. The frontend
renders each one with an Execute button; clicking sends the action ID back
to `POST /api/heal/execute`, which calls one of four narrowly-scoped write
methods on `OMClient`. We never expose other write paths.

We deliberately keep the action set small and capability-bound:

- `trigger-pipeline`     — re-trigger a metadata ingestion pipeline owned by
                            the suspect's source service. Effect: refresh
                            metadata, profiling, lineage.
- `tag-suspect`          — apply `GovernanceStatus.In-Transition` to the
                            suspect entity. Effect: visible flag in OM that
                            this entity is under investigation.
- `announce-investigation` — post an Announcement on the target entity that
                            's visible to anyone viewing the entity in OM.
- `mark-dq-rerun`        — post a `Queued` test result on the suspect's
                            failing DQ test. Effect: signals a fresh run.

For each cause card we synthesize 1–3 actions; the top suspect always gets
the trigger-pipeline + tag pair if a pipeline exists for its service, plus
an announcement on the target.
"""

from __future__ import annotations

import uuid
from typing import Any

import structlog

from ..models import HealAction
from ..om_client import OMClient, OMClientError


log = structlog.get_logger("heal")


_ALLOWED_TAG = "GovernanceStatus.In-Transition"


def _service_of(fqn: str) -> str:
    return fqn.split(".", 1)[0]


async def _pick_pipeline(om: OMClient, service: str) -> dict[str, Any] | None:
    """Pick the best ingestion pipeline for `service` to re-trigger. Prefers
    `metadata` type over `profiler`/`lineage`."""
    try:
        r = await om.list_ingestion_pipelines(service=service, limit=20)
    except OMClientError:
        return None
    pipelines = r.get("data") or []
    if not pipelines:
        return None
    # Sort metadata pipelines first, profiler second, lineage third.
    rank = {"metadata": 0, "profiler": 1, "lineage": 2, "autoClassification": 3}
    pipelines.sort(key=lambda p: rank.get(p.get("pipelineType", ""), 9))
    return pipelines[0]


async def synthesize_heal_actions(
    om: OMClient,
    *,
    target_fqn: str,
    target_id: str,
    suspect_fqns: list[str],
    suspect_ids: dict[str, str],
    suspect_test_fqns: dict[str, str],
) -> list[HealAction]:
    """Build the suggested-action list for a why-change investigation.

    Args:
        target_fqn / target_id: the entity the user asked about (the metric).
        suspect_fqns: top-ranked upstream suspects (in rank order).
        suspect_ids: map fqn → table id, for entities we already enriched.
        suspect_test_fqns: map suspect_fqn → DQ-test FQN if the suspect was
            flagged via a DQ anomaly.
    """
    actions: list[HealAction] = []

    # 1) Always offer: re-trigger metadata ingestion for the TARGET'S service.
    target_svc = _service_of(target_fqn)
    pipe = await _pick_pipeline(om, target_svc)
    if pipe and pipe.get("id"):
        actions.append(
            HealAction(
                id=uuid.uuid4().hex[:12],
                kind="trigger-pipeline",
                title=f"Re-run metadata ingestion for `{target_svc}`",
                description=(
                    "Refreshes metadata, profile, and lineage for the target's "
                    "service. Useful when the catalog is suspected to be stale."
                ),
                target_label=pipe.get("displayName") or pipe.get("name") or pipe["id"],
                target_id=pipe["id"],
                target_kind="ingestionPipeline",
                risk="low",
                params={
                    "service": target_svc,
                    "pipeline_type": pipe.get("pipelineType"),
                },
            )
        )

    # 2) For the TOP suspect: re-trigger ingestion on its source service if
    # different from target's, plus tag and DQ-rerun.
    for rank, sfqn in enumerate(suspect_fqns[:2]):
        svc = _service_of(sfqn)
        if rank == 0 and svc != target_svc:
            spipe = await _pick_pipeline(om, svc)
            if spipe and spipe.get("id"):
                actions.append(
                    HealAction(
                        id=uuid.uuid4().hex[:12],
                        kind="trigger-pipeline",
                        title=f"Re-run ingestion for suspect's source `{svc}`",
                        description=(
                            f"Refreshes metadata for `{svc}`, where the top "
                            "suspect lives. Catches schema drift or column "
                            "rename that may have caused the issue upstream."
                        ),
                        target_label=spipe.get("displayName")
                        or spipe.get("name")
                        or spipe["id"],
                        target_id=spipe["id"],
                        target_kind="ingestionPipeline",
                        risk="low",
                        params={"service": svc, "pipeline_type": spipe.get("pipelineType")},
                    )
                )

        sid = suspect_ids.get(sfqn)
        if sid:
            actions.append(
                HealAction(
                    id=uuid.uuid4().hex[:12],
                    kind="tag-suspect",
                    title=f"Tag `{sfqn.split('.')[-1]}` as `In-Transition`",
                    description=(
                        f"Applies `{_ALLOWED_TAG}` to flag the suspect entity "
                        "as under investigation. Visible to anyone viewing it "
                        "in OpenMetadata."
                    ),
                    target_label=sfqn.split(".")[-1],
                    target_id=sid,
                    target_kind="table",
                    risk="low",
                    params={"tag_fqn": _ALLOWED_TAG, "entity_fqn": sfqn},
                )
            )

        # DQ rerun: only if we have a test FQN for this suspect
        tc_fqn = suspect_test_fqns.get(sfqn)
        if tc_fqn:
            actions.append(
                HealAction(
                    id=uuid.uuid4().hex[:12],
                    kind="mark-dq-rerun",
                    title=f"Mark `{tc_fqn.split('.')[-1]}` as queued for rerun",
                    description=(
                        "Posts a `Queued` test-case result on the failing DQ "
                        "test. The catalog will reflect that a fresh run is "
                        "in flight (visible in the Quality tab)."
                    ),
                    target_label=tc_fqn.split(".")[-1],
                    target_id=tc_fqn,
                    target_kind="testCase",
                    risk="low",
                    params={
                        "status": "Queued",
                        "result": (
                            "Lighthouse triaged this as a likely root cause; "
                            "queueing a fresh test run."
                        ),
                    },
                )
            )

    # 3) Always offer announcement on the TARGET so owners see the issue.
    actions.append(
        HealAction(
            id=uuid.uuid4().hex[:12],
            kind="announce-investigation",
            title=f"Announce investigation on `{target_fqn.split('.')[-1]}`",
            description=(
                "Posts a 1-hour Announcement on the target entity. Anyone "
                "viewing the entity in OpenMetadata sees a banner with the "
                "investigation summary."
            ),
            target_label=target_fqn.split(".")[-1],
            target_id=target_fqn,
            target_kind="table",
            risk="low",
            params={
                "about": f"<#E::table::{target_fqn}>",
                "message": (
                    f"Lighthouse opened an investigation on `{target_fqn}`. "
                    f"Top suspect: `{suspect_fqns[0]}`."
                    if suspect_fqns
                    else f"Lighthouse opened an investigation on `{target_fqn}`."
                ),
            },
        )
    )

    return actions
