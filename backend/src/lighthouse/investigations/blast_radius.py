"""Investigation 2 — "What breaks if I change this?"

Walks lineage downstream from a target, fetches ownership/tier/tags for each
hop, classifies criticality, groups by owner, and asks gpt-4o-mini to draft
a copy-paste Slack/email summary.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

import structlog

from ..llm import LLMClient
from ..models import (
    Citation,
    ImpactItem,
    InvestigationResult,
    LineageEdge,
    LineageGraph,
    LineageNode,
    OwnerNotification,
    StepEvent,
)
from ..om_client import OMClient, OMClientError
from .base import (
    OnStep,
    ensure_callable,
    first_owner_name,
    fqn_to_id,
    has_pii,
    list_tag_fqns,
    tier_of,
)


log = structlog.get_logger("blast_radius")


def _classify(entity: dict[str, Any]) -> str:
    """Return 'critical' | 'important' | 'normal'."""
    tier = (tier_of(entity) or "").lower()
    if tier in ("tier1", "1") or has_pii(entity):
        return "critical"
    if tier in ("tier2", "2") or first_owner_name(entity):
        return "important"
    return "normal"


async def _emit(on_step: OnStep, **kwargs: Any) -> None:
    await on_step(StepEvent(timestamp=datetime.utcnow(), **kwargs))


def _build_graph(
    om: OMClient,
    target_fqn: str,
    lineage: dict[str, Any],
    enriched: dict[str, dict[str, Any]],
    classification: dict[str, str],
) -> LineageGraph:
    nodes_out: list[LineageNode] = []
    edges_out: list[LineageEdge] = []
    fqn_by_id: dict[str, str] = {}

    raw_nodes = list(lineage.get("nodes") or [])
    target_id_in_api = (lineage.get("entity") or {}).get("id")
    if target_id_in_api and not any(n["id"] == target_id_in_api for n in raw_nodes):
        raw_nodes.append(
            {
                "id": target_id_in_api,
                "fullyQualifiedName": target_fqn,
                "name": target_fqn.split(".")[-1],
                "type": "table",
            }
        )

    for n in raw_nodes:
        fqn = n.get("fullyQualifiedName") or ""
        fqn_by_id[n["id"]] = fqn
        ent = enriched.get(fqn) or {}
        crit = classification.get(fqn)
        nodes_out.append(
            LineageNode(
                id=fqn_to_id(fqn) or n["id"],
                fqn=fqn,
                name=n.get("displayName") or n.get("name") or fqn.split(".")[-1],
                entity_type=n.get("type", "table"),
                service=(ent.get("service") or {}).get("name"),
                database=(ent.get("database") or {}).get("name"),
                schema=(ent.get("databaseSchema") or {}).get("name"),
                owner=first_owner_name(ent),
                tier=tier_of(ent),
                tags=list_tag_fqns(ent),
                criticality=crit if crit in ("critical", "important", "normal") else None,
                is_target=(fqn == target_fqn),
                sandbox_url=om.ui_url_for_table(fqn) if n.get("type", "table") == "table" else None,
                depth=0,
            )
        )

    for e in lineage.get("downstreamEdges") or []:
        f_fqn = fqn_by_id.get(e["fromEntity"])
        t_fqn = fqn_by_id.get(e["toEntity"])
        if not (f_fqn and t_fqn):
            continue
        edges_out.append(
            LineageEdge(
                id=f"{fqn_to_id(f_fqn)}->{fqn_to_id(t_fqn)}",
                source=fqn_to_id(f_fqn),
                target=fqn_to_id(t_fqn),
                label="down",
            )
        )
    for e in lineage.get("upstreamEdges") or []:
        f_fqn = fqn_by_id.get(e["fromEntity"])
        t_fqn = fqn_by_id.get(e["toEntity"])
        if not (f_fqn and t_fqn):
            continue
        edges_out.append(
            LineageEdge(
                id=f"{fqn_to_id(f_fqn)}->{fqn_to_id(t_fqn)}",
                source=fqn_to_id(f_fqn),
                target=fqn_to_id(t_fqn),
                label="up",
            )
        )

    return LineageGraph(nodes=nodes_out, edges=edges_out)


async def run(
    target_fqn: str,
    on_step: OnStep | None,
    om: OMClient,
    llm: LLMClient,
) -> InvestigationResult:
    on_step = ensure_callable(on_step)
    sb_url = om.ui_url_for_table(target_fqn)

    # 1) resolve target -----------------------------------------------------
    await _emit(on_step, step_id="resolve", title=f"Resolving target table  {target_fqn}", status="start")
    try:
        target = await om.get_table(target_fqn, fields="owners,tags,columns")
    except OMClientError as exc:
        await _emit(on_step, step_id="resolve", title=str(exc), status="error")
        raise
    target_owner = first_owner_name(target)
    await _emit(
        on_step,
        step_id="resolve",
        title=f"Loaded {target.get('name')} (owner: {target_owner or 'none'}, tier: {tier_of(target) or '—'})",
        status="ok",
    )

    # 2) walk lineage downstream -------------------------------------------
    await _emit(on_step, step_id="lineage", title="Walking lineage downstream (depth 3)…", status="start")
    lineage = await om.get_lineage("table", target_fqn, upstream_depth=1, downstream_depth=3)
    nodes_meta = lineage.get("nodes") or []

    # Identify which nodes are downstream of target by BFS over downstreamEdges.
    fqn_by_id = {n["id"]: n["fullyQualifiedName"] for n in nodes_meta}
    target_id = (lineage.get("entity") or {}).get("id")
    if target_id is None:
        for n in nodes_meta:
            if n.get("fullyQualifiedName") == target_fqn:
                target_id = n.get("id")
                break

    adj: dict[str, list[str]] = {}
    for e in lineage.get("downstreamEdges") or []:
        adj.setdefault(e["fromEntity"], []).append(e["toEntity"])

    downstream_fqns: list[str] = []
    if target_id:
        seen = {target_id}
        q = [target_id]
        while q:
            nxt: list[str] = []
            for cur in q:
                for child in adj.get(cur, []):
                    if child in seen:
                        continue
                    seen.add(child)
                    fqn = fqn_by_id.get(child)
                    if fqn and fqn != target_fqn:
                        downstream_fqns.append(fqn)
                    nxt.append(child)
            q = nxt

    await _emit(
        on_step,
        step_id="lineage",
        title=f"Found {len(downstream_fqns)} downstream tables across {len(lineage.get('downstreamEdges') or [])} edges",
        status="ok",
        payload={"downstream_count": len(downstream_fqns)},
    )

    # 3) Enrich each downstream node ---------------------------------------
    await _emit(on_step, step_id="enrich", title="Fetching ownership/tier/tags for each hop…", status="start")
    enriched: dict[str, dict[str, Any]] = {target_fqn: target}
    for fqn in downstream_fqns:
        try:
            enriched[fqn] = await om.get_table(fqn, fields="owners,tags,columns")
        except OMClientError as exc:
            log.warning("enrich_failed", fqn=fqn, err=repr(exc))
            enriched[fqn] = {"fullyQualifiedName": fqn}
    await _emit(on_step, step_id="enrich", title=f"Enriched {len(enriched)} tables", status="ok")

    # 4) Classify ----------------------------------------------------------
    classification: dict[str, str] = {}
    impact_items: list[ImpactItem] = []
    for fqn in downstream_fqns:
        ent = enriched[fqn]
        crit = _classify(ent)
        classification[fqn] = crit
        impact_items.append(
            ImpactItem(
                fqn=fqn,
                name=fqn.split(".")[-1],
                entity_type="table",
                criticality=crit,  # type: ignore[arg-type]
                owner=first_owner_name(ent),
                tier=tier_of(ent),
                tags=list_tag_fqns(ent),
                sandbox_url=om.ui_url_for_table(fqn),
            )
        )
    classification[target_fqn] = "critical"  # the source of change is always critical to itself

    # Sort by criticality (critical > important > normal) then name
    crit_rank = {"critical": 0, "important": 1, "normal": 2}
    impact_items.sort(key=lambda i: (crit_rank.get(i.criticality, 9), i.name))

    crit_count = sum(1 for i in impact_items if i.criticality == "critical")
    imp_count = sum(1 for i in impact_items if i.criticality == "important")
    norm_count = sum(1 for i in impact_items if i.criticality == "normal")

    await _emit(
        on_step,
        step_id="classify",
        title=f"Classified impact: {crit_count} critical · {imp_count} important · {norm_count} normal",
        status="ok",
    )

    # 5) Group by owner ----------------------------------------------------
    by_owner: dict[str, list[ImpactItem]] = defaultdict(list)
    for item in impact_items:
        by_owner[item.owner or "<unowned>"].append(item)

    notifications: list[OwnerNotification] = []
    for owner, items in by_owner.items():
        # Owner-level criticality = max of items
        max_crit = "normal"
        for i in items:
            if crit_rank[i.criticality] < crit_rank[max_crit]:
                max_crit = i.criticality
        notifications.append(
            OwnerNotification(
                owner=owner,
                impacted_entities=[i.fqn for i in items],
                criticality=max_crit,  # type: ignore[arg-type]
                sandbox_url=(om.ui_url_for_user(owner) if owner != "<unowned>" else None),
            )
        )
    notifications.sort(key=lambda n: (crit_rank[n.criticality], n.owner))

    await _emit(
        on_step,
        step_id="owners",
        title=f"Grouped {len(impact_items)} impacted tables under {len(notifications)} owner(s)",
        status="ok",
    )

    # 6) Draft Slack-ready summary -----------------------------------------
    await _emit(on_step, step_id="draft", title="Drafting copy-paste Slack message via gpt-4o-mini…", status="start")
    bullet_lines: list[str] = []
    for n in notifications:
        marker = {"critical": "🔴", "important": "🟠", "normal": "🟢"}[n.criticality]
        bullet_lines.append(
            f"  {marker} **{n.owner}** ({n.criticality}) — owns: "
            + ", ".join(f"`{f.split('.')[-1]}`" for f in n.impacted_entities[:6])
            + (f" (+{len(n.impacted_entities) - 6} more)" if len(n.impacted_entities) > 6 else "")
        )
    user_prompt = (
        f"You're drafting a heads-up Slack message for the data team about a change to "
        f"`{target_fqn}` (tier: {tier_of(target) or 'untiered'}).\n\n"
        f"Downstream blast-radius: {crit_count} critical, {imp_count} important, "
        f"{norm_count} normal tables across {len(notifications)} owners.\n\n"
        "Owners and their impacted tables:\n" + "\n".join(bullet_lines) + "\n\n"
        "Write a short Slack-ready message (markdown). Lead with the headline. "
        "List the @owners by criticality. Do not invent owners or tables. "
        "Plain text, no preamble, no quotes around the whole thing — just the "
        "text I would paste into Slack."
    )
    system_prompt = (
        "You are a concise, professional communicator drafting internal data-team "
        "change announcements. Output only the message body."
    )
    try:
        slack = await llm.draft_text(
            system=system_prompt,
            user=user_prompt,
            max_tokens=400,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("draft_failed", err=repr(exc))
        slack = "*Heads-up:* change to `{}` will affect {} downstream tables across {} owners. See impact list.".format(
            target_fqn, len(impact_items), len(notifications)
        )
    await _emit(on_step, step_id="draft", title="Slack message drafted", status="ok")

    # 7) Build the result --------------------------------------------------
    graph = _build_graph(om, target_fqn, lineage, enriched, classification)

    citations: list[Citation] = [Citation(n=1, label=f"Target: {target_fqn}", url=sb_url)]
    for i, item in enumerate(impact_items[:5], start=2):
        citations.append(Citation(n=i, label=f"Impacted: {item.fqn}", url=item.sandbox_url or sb_url))

    summary = (
        f"{len(impact_items)} downstream tables, {crit_count} critical · "
        f"{imp_count} important across {len(notifications)} owners"
    )

    return InvestigationResult(
        investigation_type="blast-radius",
        target_fqn=target_fqn,
        target_kind="table",
        summary=summary,
        narrative=slack,  # markdown Slack-ready string
        confidence=("high" if impact_items else "low"),
        lineage=graph,
        impact_items=impact_items,
        notifications=notifications,
        citations=citations,
        sandbox_url=sb_url,
    )
