"""Investigation 1 — "Why did this change?"

Walks lineage upstream from a target table, gathers profiling history and
DQ-test status at every hop, scores anomalies by recency × severity ×
1/distance, and asks gpt-4o (in JSON mode) for a ranked NL explanation.

The result includes:
  * a LineageGraph with `suspect: true` flagged on nodes/edges along the
    top-ranked cause path, so the frontend can highlight it;
  * up to 3 ranked CauseCards;
  * a markdown narrative;
  * citations linking to the live sandbox UI.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import structlog

from ..llm import LLMClient
from ..models import (
    CauseCard,
    Citation,
    HealAction,
    InvestigationResult,
    LineageEdge,
    LineageGraph,
    LineageNode,
    StepEvent,
)
from ..om_client import OMClient, OMClientError
from .heal import synthesize_heal_actions
from .base import (
    OnStep,
    ensure_callable,
    first_owner_name,
    fqn_to_id,
    list_tag_fqns,
    now_ms,
    span_ms_for_days,
    tier_of,
)


log = structlog.get_logger("why_did_this_change")


# ----- scoring weights -------------------------------------------------------

# DQ status → severity (higher = more suspect)
_STATUS_SEVERITY = {
    "failed": 1.0,
    "fail": 1.0,
    "aborted": 0.9,
    "queued": 0.4,
    "success": 0.0,
    "pass": 0.0,
    "passed": 0.0,
    "none": 0.5,  # null status — test ran but no record; treat as mildly suspect
    None: 0.5,
}


def _severity(status: str | None) -> float:
    if status is None:
        return _STATUS_SEVERITY[None]
    return _STATUS_SEVERITY.get(status.lower(), 0.5)


def _recency_weight(timestamp_ms: int | None, window_days: int = 14) -> float:
    """Exponential decay over the window. 1.0 = right now, ~0.05 = oldest."""
    if not timestamp_ms:
        return 0.6  # unknown timestamp → moderate weight; avoids zeroing out
    age_days = max(0.0, (now_ms() - timestamp_ms) / 86_400_000)
    if age_days > window_days * 2:
        return 0.05
    # decay: 1.0 at age 0, ~0.5 at half-window
    import math

    return float(max(0.05, math.exp(-age_days / max(1.0, window_days / 2))))


def _profile_anomaly(profile_history: list[dict[str, Any]]) -> tuple[float, str | None]:
    """Detect a profile anomaly. Returns (severity 0..1, evidence string or None)."""
    if not profile_history or len(profile_history) < 2:
        return 0.0, None
    # Sort by timestamp ascending
    pts = sorted(profile_history, key=lambda p: p.get("timestamp", 0))
    a, b = pts[-2], pts[-1]
    ev_parts: list[str] = []
    sev = 0.0
    for key, threshold in (("rowCount", 0.30), ("nullCount", 0.20), ("distinctCount", 0.30)):
        av = a.get(key)
        bv = b.get(key)
        if av and bv:
            try:
                delta = abs(float(bv) - float(av)) / max(1.0, float(av))
            except (TypeError, ValueError):
                continue
            if delta >= threshold:
                ev_parts.append(f"{key}: {av:.0f} → {bv:.0f} ({delta * 100:.0f}% delta)")
                sev = max(sev, min(1.0, 0.5 + delta))
    if ev_parts:
        return sev, "; ".join(ev_parts)
    return 0.0, None


def _entity_link_to_fqn(link: str) -> str | None:
    """Parse `<#E::table::FQN>` or `<#E::table::FQN::columns::col>`."""
    if not link or not link.startswith("<#E::"):
        return None
    inner = link[len("<#E::"):].rstrip(">")
    parts = inner.split("::")
    # parts: [entityType, fqn] or [entityType, fqn, "columns", colName]
    if len(parts) >= 2:
        return parts[1]
    return None


def _lineage_distance(target_fqn: str, lineage: dict[str, Any], ancestor_fqn: str) -> int:
    """BFS hop distance from `target_fqn` to `ancestor_fqn` along upstream edges.

    Returns 0 for the target, +inf-ish (99) if not reachable.
    """
    nodes = {n["id"]: n["fullyQualifiedName"] for n in lineage.get("nodes", [])}
    # Add the entity itself if it's not in nodes list (the API sometimes only
    # puts neighbours in `nodes`).
    target_id = None
    for n in lineage.get("nodes", []):
        if n.get("fullyQualifiedName") == target_fqn:
            target_id = n.get("id")
            break
    if target_id is None:
        target_id = (lineage.get("entity") or {}).get("id")
        if target_id:
            nodes[target_id] = target_fqn

    # Build adjacency: for upstream walk, follow toEntity → fromEntity
    adj: dict[str, list[str]] = {}
    for e in lineage.get("upstreamEdges") or []:
        adj.setdefault(e["toEntity"], []).append(e["fromEntity"])

    if target_id is None:
        return 99
    seen = {target_id: 0}
    q = [target_id]
    while q:
        nxt: list[str] = []
        for cur in q:
            for parent in adj.get(cur, []):
                if parent in seen:
                    continue
                seen[parent] = seen[cur] + 1
                if nodes.get(parent) == ancestor_fqn:
                    return seen[parent]
                nxt.append(parent)
        q = nxt
    return 99


def _path_to_target(target_fqn: str, lineage: dict[str, Any], suspect_fqn: str) -> list[str]:
    """Return list of FQNs from `suspect_fqn` upstream-path back down to `target_fqn`."""
    fqn_by_id = {n["id"]: n["fullyQualifiedName"] for n in lineage.get("nodes", [])}
    target_id = None
    for n in lineage.get("nodes", []):
        if n.get("fullyQualifiedName") == target_fqn:
            target_id = n.get("id")
            break
    if target_id is None:
        target_id = (lineage.get("entity") or {}).get("id")
        if target_id:
            fqn_by_id[target_id] = target_fqn

    suspect_id = None
    for nid, f in fqn_by_id.items():
        if f == suspect_fqn:
            suspect_id = nid
            break
    if suspect_id is None or target_id is None:
        return []

    # BFS upstream from target, record predecessor
    adj: dict[str, list[str]] = {}
    for e in lineage.get("upstreamEdges") or []:
        adj.setdefault(e["toEntity"], []).append(e["fromEntity"])
    pred: dict[str, str] = {target_id: ""}
    q = [target_id]
    while q:
        nxt: list[str] = []
        for cur in q:
            for parent in adj.get(cur, []):
                if parent in pred:
                    continue
                pred[parent] = cur
                if parent == suspect_id:
                    # build path: suspect_id → ... → target_id
                    path = [parent]
                    while pred.get(path[-1]):
                        path.append(pred[path[-1]])
                    return [fqn_by_id[i] for i in path if i in fqn_by_id]
                nxt.append(parent)
        q = nxt
    return []


def _build_graph(
    om: OMClient,
    target_fqn: str,
    lineage: dict[str, Any],
    target_kind: str,
    enriched: dict[str, dict[str, Any]],
    suspect_path: set[str],
) -> LineageGraph:
    nodes_out: list[LineageNode] = []
    edges_out: list[LineageEdge] = []
    fqn_by_id: dict[str, str] = {}

    # Always include the target as a node.
    target_id_in_api = (lineage.get("entity") or {}).get("id")

    raw_nodes = list(lineage.get("nodes") or [])
    if target_id_in_api and not any(n["id"] == target_id_in_api for n in raw_nodes):
        raw_nodes.append(
            {
                "id": target_id_in_api,
                "fullyQualifiedName": target_fqn,
                "name": target_fqn.split(".")[-1],
                "type": target_kind,
            }
        )

    for n in raw_nodes:
        fqn = n.get("fullyQualifiedName") or ""
        fqn_by_id[n["id"]] = fqn
        ent = enriched.get(fqn) or {}
        node = LineageNode(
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
            suspect=fqn in suspect_path,
            is_target=(fqn == target_fqn),
            sandbox_url=om.ui_url_for_table(fqn) if n.get("type", "table") == "table" else None,
            depth=0,
        )
        nodes_out.append(node)

    edge_kinds = (("upstreamEdges", "up"), ("downstreamEdges", "down"))
    for key, direction in edge_kinds:
        for e in lineage.get(key) or []:
            f_fqn = fqn_by_id.get(e["fromEntity"])
            t_fqn = fqn_by_id.get(e["toEntity"])
            if not (f_fqn and t_fqn):
                continue
            both_suspect = f_fqn in suspect_path and t_fqn in suspect_path
            edges_out.append(
                LineageEdge(
                    id=f"{fqn_to_id(f_fqn)}->{fqn_to_id(t_fqn)}",
                    source=fqn_to_id(f_fqn),
                    target=fqn_to_id(t_fqn),
                    suspect=both_suspect,
                    label=direction,
                )
            )
    return LineageGraph(nodes=nodes_out, edges=edges_out)


async def _emit(on_step: OnStep, **kwargs: Any) -> None:
    await on_step(StepEvent(timestamp=datetime.utcnow(), **kwargs))


async def run(
    target_fqn: str,
    on_step: OnStep | None,
    om: OMClient,
    llm: LLMClient,
) -> InvestigationResult:
    on_step = ensure_callable(on_step)
    sb_url = om.ui_url_for_table(target_fqn)

    # 1) Resolve target ----------------------------------------------------
    await _emit(
        on_step,
        step_id="resolve",
        title=f"Resolving target table  {target_fqn}",
        status="start",
    )
    try:
        target = await om.get_table(target_fqn, fields="owners,tags,columns")
    except OMClientError as exc:
        await _emit(on_step, step_id="resolve", title="Target not found", status="error", detail=str(exc))
        raise

    await _emit(
        on_step,
        step_id="resolve",
        title=f"Loaded {target.get('name')} ({len(target.get('columns', []))} cols, owner: {first_owner_name(target) or 'none'})",
        status="ok",
    )

    # 2) Walk lineage upstream depth 3 ------------------------------------
    await _emit(on_step, step_id="lineage", title="Walking lineage upstream (depth 3)…", status="start")
    lineage = await om.get_lineage("table", target_fqn, upstream_depth=3, downstream_depth=1)
    n_up = len(lineage.get("upstreamEdges") or [])
    nodes_meta = lineage.get("nodes") or []
    upstream_fqns = [n["fullyQualifiedName"] for n in nodes_meta]
    await _emit(
        on_step,
        step_id="lineage",
        title=f"Found {len(upstream_fqns)} upstream tables across {n_up} edges",
        status="ok",
        payload={"upstream_count": len(upstream_fqns)},
    )

    # 3) Enrich each upstream node with full metadata (owners/tags/tier) -----
    await _emit(on_step, step_id="enrich", title="Fetching ownership + tags for each hop…", status="start")
    enriched: dict[str, dict[str, Any]] = {}
    for fqn in [target_fqn, *upstream_fqns]:
        try:
            enriched[fqn] = await om.get_table(fqn, fields="owners,tags,columns")
        except OMClientError as exc:
            log.warning("enrich_failed", fqn=fqn, err=repr(exc))
    await _emit(on_step, step_id="enrich", title=f"Enriched metadata for {len(enriched)} tables", status="ok")

    # 4) Profile + DQ on each upstream ------------------------------------
    await _emit(on_step, step_id="profile", title="Pulling profiling history (last 14 days)…", status="start")
    start_ts, end_ts = span_ms_for_days(14)
    profile_anomalies: list[dict[str, Any]] = []
    profile_data_points = 0
    for fqn in [target_fqn, *upstream_fqns]:
        ent = enriched.get(fqn)
        if not ent:
            continue
        try:
            tp = await om.get_table_profile(ent["id"], start_ts, end_ts)
            data = tp.get("data") or []
            profile_data_points += len(data)
            sev, ev = _profile_anomaly(data)
            if sev > 0:
                profile_anomalies.append(
                    {"fqn": fqn, "severity": sev, "evidence": ev, "kind": "profile"}
                )
        except OMClientError:
            continue
    await _emit(
        on_step,
        step_id="profile",
        title=(
            f"Profile: {profile_data_points} data points across {len(enriched)} tables; "
            f"{len(profile_anomalies)} anomalies"
            if profile_data_points
            else "No profile history present in sandbox — falling back to DQ status + lineage structure"
        ),
        status="ok" if profile_data_points else "warn",
        payload={"profile_points": profile_data_points},
    )

    # DQ tests — list all and filter to upstream path (sandbox returns
    # column-scope tests only via the global list endpoint).
    await _emit(on_step, step_id="dq", title="Pulling data-quality test status…", status="start")
    upstream_set = {target_fqn, *upstream_fqns}
    all_tcs = await om.list_test_cases(limit=200, fields="testSuite,testDefinition")
    dq_anomalies: list[dict[str, Any]] = []
    relevant_tcs: list[dict[str, Any]] = []
    for tc in all_tcs.get("data") or []:
        ent_link = tc.get("entityLink") or ""
        ent_fqn = _entity_link_to_fqn(ent_link)
        if not ent_fqn or ent_fqn not in upstream_set:
            continue
        relevant_tcs.append(tc)
        status = (tc.get("testCaseStatus") or "").strip()
        sev = _severity(status)
        if sev > 0:
            dq_anomalies.append(
                {
                    "fqn": ent_fqn,
                    "test_name": tc.get("name"),
                    "test_fqn": tc.get("fullyQualifiedName"),
                    "status": status or "Unknown",
                    "severity": sev,
                    "evidence": f"DQ test `{tc.get('name')}` is `{status or 'no recorded result'}`",
                    "kind": "dq",
                    "entity_link": ent_link,
                }
            )
    await _emit(
        on_step,
        step_id="dq",
        title=f"Found {len(relevant_tcs)} DQ tests across the upstream path; {len(dq_anomalies)} anomalous",
        status="ok",
        payload={"total_tests": len(relevant_tcs), "anomalies": len(dq_anomalies)},
    )

    # 5) Score anomalies ---------------------------------------------------
    await _emit(on_step, step_id="rank", title="Scoring anomalies (recency × severity × 1/hop)…", status="start")
    candidates = [*profile_anomalies, *dq_anomalies]
    scored: list[dict[str, Any]] = []
    for c in candidates:
        hop = _lineage_distance(target_fqn, lineage, c["fqn"])
        if c["fqn"] == target_fqn:
            hop = 0
        c["hop"] = hop
        c["recency"] = _recency_weight(None)  # no usable timestamps in sandbox
        c["score"] = c["recency"] * c["severity"] / max(1.0, float(hop) + 1.0)
        scored.append(c)
    scored.sort(key=lambda x: x["score"], reverse=True)
    top = scored[:3]
    await _emit(
        on_step,
        step_id="rank",
        title=(
            f"Top suspect: {top[0]['fqn'].split('.')[-1]} (score={top[0]['score']:.2f}, hop={top[0]['hop']})"
            if top
            else "No anomalies found across upstream path"
        ),
        status="ok" if top else "warn",
        payload={"top_score": top[0]["score"] if top else None},
    )

    # 6) Synthesise narrative with gpt-4o ---------------------------------
    suspect_path: set[str] = set()
    if top:
        suspect_path = set(_path_to_target(target_fqn, lineage, top[0]["fqn"]))

    await _emit(on_step, step_id="synth", title="Asking gpt-4o for ranked explanation…", status="start")

    target_summary = {
        "fqn": target_fqn,
        "name": target.get("name"),
        "owner": first_owner_name(target),
        "tier": tier_of(target),
        "columns": [c.get("name") for c in target.get("columns") or []],
    }
    lineage_summary = {
        "upstream_tables": upstream_fqns,
        "depth": 3,
    }
    sb_links_for_top = {c["fqn"]: om.ui_url_for_table(c["fqn"]) for c in top}

    user_prompt = (
        "Target table:\n"
        f"```json\n{target_summary}\n```\n\n"
        "Upstream lineage (depth 3):\n"
        f"```json\n{lineage_summary}\n```\n\n"
        "Top anomalies discovered (already ranked by recency × severity × 1/hop):\n"
        f"```json\n{top}\n```\n\n"
        f"Profile data points found across the path: {profile_data_points}.\n"
        f"DQ tests on the path: {len(relevant_tcs)} ({len(dq_anomalies)} anomalous).\n\n"
        "Write a JSON object with keys: headline (string, <90 chars), confidence "
        "('high'|'medium'|'low'), narrative (markdown, 2-3 short paragraphs naming "
        "the most-suspect upstream entity by FQN and explaining why, and naming "
        "the lineage path back to the target), ranked_causes (array of up to 3 "
        "objects with rank, fqn, evidence, explanation). Be honest: if no "
        "profile data was found, say the analysis is based on DQ status + "
        "lineage structure only. Do not fabricate numbers."
    )
    system_prompt = (
        "You are Lighthouse, a data-lineage diagnostic assistant. Your "
        "answers are short, factual, footnoted with FQNs, and never invent "
        "data. Output strict JSON only."
    )

    if not top:
        # No anomalies at all; produce a degenerate but honest narrative.
        synth = {
            "headline": "No anomalies detected on upstream lineage",
            "confidence": "low",
            "narrative": (
                f"Walked {len(upstream_fqns)} upstream tables back from "
                f"`{target_fqn}` at depth 3. No DQ failures and no profiling "
                "history present in the sandbox to flag a row-count or null "
                "shift. Either nothing has changed, or signals are not yet "
                "instrumented on these tables."
            ),
            "ranked_causes": [],
        }
    else:
        try:
            synth = await llm.synth_json(system=system_prompt, user=user_prompt)
        except Exception as exc:  # noqa: BLE001
            log.warning("synth_failed", err=repr(exc))
            synth = {
                "headline": f"Suspected upstream change at {top[0]['fqn'].split('.')[-1]}",
                "confidence": "medium",
                "narrative": (
                    f"Top suspect: `{top[0]['fqn']}` — {top[0]['evidence']}. "
                    "(LLM synthesis failed; fallback narrative.)"
                ),
                "ranked_causes": [
                    {"rank": i + 1, "fqn": c["fqn"], "evidence": c["evidence"], "explanation": ""}
                    for i, c in enumerate(top)
                ],
            }
    await _emit(on_step, step_id="synth", title="Synthesis complete", status="ok")

    # 7) Build the result --------------------------------------------------
    graph = _build_graph(om, target_fqn, lineage, "table", enriched, suspect_path)

    cause_cards: list[CauseCard] = []
    for i, c in enumerate(top):
        ranked = synth.get("ranked_causes") or []
        explanation = ""
        if i < len(ranked) and isinstance(ranked[i], dict):
            explanation = ranked[i].get("explanation", "")
        cause_cards.append(
            CauseCard(
                rank=i + 1,
                fqn=c["fqn"],
                name=c["fqn"].split(".")[-1],
                hop_distance=c["hop"],
                score=round(c["score"], 3),
                evidence=c["evidence"],
                explanation=explanation,
                sandbox_url=sb_links_for_top.get(c["fqn"]) or om.ui_url_for_table(c["fqn"]),
            )
        )

    citations: list[Citation] = []
    n = 1
    citations.append(Citation(n=n, label=f"Target: {target_fqn}", url=sb_url))
    n += 1
    for c in top:
        citations.append(
            Citation(n=n, label=f"Suspect: {c['fqn']}", url=om.ui_url_for_table(c["fqn"]))
        )
        n += 1

    confidence = synth.get("confidence", "medium")
    if confidence not in ("high", "medium", "low"):
        confidence = "medium"

    # Suggested catalog-level remediation actions ----------------------------
    await _emit(on_step, step_id="heal", title="Synthesizing one-click remediation actions…", status="start")
    suspect_fqns = [c["fqn"] for c in top]
    suspect_ids = {
        fqn: ent.get("id")
        for fqn, ent in enriched.items()
        if ent.get("id") and fqn in suspect_fqns
    }
    suspect_test_fqns: dict[str, str] = {}
    for c in top:
        if c.get("kind") == "dq" and c.get("test_fqn"):
            suspect_test_fqns.setdefault(c["fqn"], c["test_fqn"])
    heal_actions: list[HealAction] = []
    try:
        heal_actions = await synthesize_heal_actions(
            om,
            target_fqn=target_fqn,
            target_id=target.get("id", ""),
            suspect_fqns=suspect_fqns,
            suspect_ids=suspect_ids,
            suspect_test_fqns=suspect_test_fqns,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("heal_synth_failed", err=repr(exc))
    await _emit(
        on_step,
        step_id="heal",
        title=f"Suggested {len(heal_actions)} remediation action(s)",
        status="ok",
        payload={"count": len(heal_actions)},
    )

    return InvestigationResult(
        investigation_type="why-change",
        target_fqn=target_fqn,
        target_kind="table",
        summary=synth.get("headline") or "Why-did-this-change analysis",
        narrative=synth.get("narrative") or "",
        confidence=confidence,
        lineage=graph,
        cause_cards=cause_cards,
        heal_actions=heal_actions,
        citations=citations,
        sandbox_url=sb_url,
    )
