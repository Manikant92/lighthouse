"""Investigation 3 — "Onboard me to this domain."

Takes a database (or schema) FQN, fetches all tables in scope, ranks by
importance (tier + owner + description + columns + row count + DQ tests),
and produces a 2-page markdown briefing with footnoted citations linking
to the live sandbox UI.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from datetime import datetime
from typing import Any

import structlog

from ..llm import LLMClient
from ..models import (
    BriefingTable,
    Citation,
    InvestigationResult,
    LineageGraph,
    StepEvent,
)
from ..om_client import OMClient, OMClientError
from .base import (
    OnStep,
    ensure_callable,
    first_owner_name,
    list_tag_fqns,
    safe_get,
    tier_of,
)


log = structlog.get_logger("onboard_me")

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(s: str | None) -> str:
    if not s:
        return ""
    return _HTML_TAG_RE.sub("", s).strip()


def _importance_score(t: dict[str, Any]) -> float:
    tier_str = (tier_of(t) or "").lower()
    tier_bonus = 0.0
    if tier_str in ("tier1", "1", "gold"):
        tier_bonus = 5.0
    elif tier_str in ("tier2", "2", "silver"):
        tier_bonus = 3.0
    elif tier_str in ("tier3", "3", "bronze"):
        tier_bonus = 1.0
    has_owner = 1 if first_owner_name(t) else 0
    has_desc = 1 if _strip_html(t.get("description")) else 0
    cols = len(t.get("columns") or [])
    row = (t.get("profile") or {}).get("rowCount") or 0
    return (
        tier_bonus
        + has_owner * 2.0
        + has_desc * 2.0
        + math.log(cols + 1)
        + math.log(float(row) + 1.0)
    )


async def _emit(on_step: OnStep, **kwargs: Any) -> None:
    await on_step(StepEvent(timestamp=datetime.utcnow(), **kwargs))


async def _list_all_tables_in_scope(
    om: OMClient, fqn: str
) -> tuple[str, list[dict[str, Any]]]:
    """Return (kind, tables) where kind in {'database','databaseSchema'}."""
    # Heuristic: 2 segments → database (service.database), 3 → schema.
    parts = fqn.split(".")
    # Try database first:
    schemas: list[dict[str, Any]] = []
    tables_basic: list[dict[str, Any]] = []
    try:
        if len(parts) >= 3:
            # Likely a schema FQN
            tt = await om.list_schema_tables(fqn, limit=200, fields="owners,tags")
            return "databaseSchema", tt.get("data") or []
        # Else assume database
        ss = await om.list_database_schemas(fqn, fields="owners,tags")
        schemas = ss.get("data") or []
        for s in schemas:
            schema_fqn = s.get("fullyQualifiedName")
            if not schema_fqn:
                continue
            tt = await om.list_schema_tables(schema_fqn, limit=200, fields="owners,tags")
            tables_basic.extend(tt.get("data") or [])
        return "database", tables_basic
    except OMClientError:
        # Fallback: try the other interpretation.
        if len(parts) >= 3:
            ss = await om.list_database_schemas(fqn, fields="owners,tags")
            for s in ss.get("data") or []:
                schema_fqn = s.get("fullyQualifiedName")
                if not schema_fqn:
                    continue
                tt = await om.list_schema_tables(schema_fqn, limit=200, fields="owners,tags")
                tables_basic.extend(tt.get("data") or [])
            return "database", tables_basic
        tt = await om.list_schema_tables(fqn, limit=200, fields="owners,tags")
        return "databaseSchema", tt.get("data") or []


async def run(
    target_fqn: str,
    on_step: OnStep | None,
    om: OMClient,
    llm: LLMClient,
) -> InvestigationResult:
    on_step = ensure_callable(on_step)

    # 1) discover scope ----------------------------------------------------
    await _emit(on_step, step_id="resolve", title=f"Resolving scope  {target_fqn}", status="start")
    kind, tables_basic = await _list_all_tables_in_scope(om, target_fqn)
    sb_url = (
        om.ui_url_for_database(target_fqn)
        if kind == "database"
        else om.ui_url_for_schema(target_fqn)
    )
    await _emit(
        on_step,
        step_id="resolve",
        title=f"Found {len(tables_basic)} tables under {kind} `{target_fqn}`",
        status="ok",
    )

    if not tables_basic:
        return InvestigationResult(
            investigation_type="onboard",
            target_fqn=target_fqn,
            target_kind=kind,  # type: ignore[arg-type]
            summary=f"No tables found under {target_fqn}",
            narrative=f"The {kind} `{target_fqn}` is empty or inaccessible.",
            confidence="low",
            sandbox_url=sb_url,
        )

    # 2) enrich each table -------------------------------------------------
    await _emit(on_step, step_id="enrich", title="Fetching details for each table…", status="start")
    enriched: list[dict[str, Any]] = []
    for t in tables_basic:
        fqn = t.get("fullyQualifiedName")
        if not fqn:
            continue
        try:
            full = await om.get_table(fqn, fields="owners,tags,columns")
            enriched.append(full)
        except OMClientError as exc:
            log.warning("enrich_failed", fqn=fqn, err=repr(exc))
    await _emit(on_step, step_id="enrich", title=f"Enriched {len(enriched)} tables", status="ok")

    # 3) DQ test counts per entity (useful for the data-quality state) -----
    await _emit(on_step, step_id="dq", title="Counting data-quality tests per table…", status="start")
    test_counts: dict[str, int] = defaultdict(int)
    test_status: dict[str, dict[str, int]] = defaultdict(lambda: {"success": 0, "failed": 0, "aborted": 0, "queued": 0, "none": 0})
    try:
        all_tcs = await om.list_test_cases(limit=200)
        for tc in all_tcs.get("data") or []:
            link = tc.get("entityLink") or ""
            if "::table::" not in link:
                continue
            inner = link.split("::table::", 1)[1].rstrip(">")
            tfqn = inner.split("::")[0]
            test_counts[tfqn] += 1
            status = (tc.get("testCaseStatus") or "none").lower()
            test_status[tfqn][status if status in test_status[tfqn] else "none"] += 1
    except OMClientError:
        pass
    await _emit(
        on_step,
        step_id="dq",
        title=f"Mapped DQ tests across the catalog ({sum(test_counts.values())} relevant)",
        status="ok",
    )

    # 4) score & rank ------------------------------------------------------
    scored: list[tuple[float, dict[str, Any]]] = []
    for t in enriched:
        score = _importance_score(t)
        fqn = t.get("fullyQualifiedName") or ""
        score += test_counts.get(fqn, 0) * 0.5
        scored.append((score, t))
    scored.sort(key=lambda p: p[0], reverse=True)
    top = scored[: min(10, len(scored))]
    await _emit(
        on_step,
        step_id="rank",
        title=f"Ranked top {len(top)} of {len(enriched)} tables by importance",
        status="ok",
    )

    briefing_tables: list[BriefingTable] = []
    for rank, (score, t) in enumerate(top, start=1):
        fqn = t.get("fullyQualifiedName") or ""
        briefing_tables.append(
            BriefingTable(
                rank=rank,
                fqn=fqn,
                name=t.get("name") or fqn.split(".")[-1],
                score=round(score, 2),
                owner=first_owner_name(t),
                tier=tier_of(t),
                description=_strip_html(t.get("description"))[:240] or None,
                column_count=len(t.get("columns") or []),
                row_count=safe_get(t, "profile", "rowCount"),
                test_count=test_counts.get(fqn, 0),
                sandbox_url=om.ui_url_for_table(fqn),
            )
        )

    # 5) Aggregate ownership + DQ state -----------------------------------
    ownership_map: dict[str, list[str]] = defaultdict(list)
    for t in enriched:
        owner = first_owner_name(t)
        if owner:
            ownership_map[owner].append(t.get("fullyQualifiedName") or "")
    tested_count = sum(1 for t in enriched if test_counts.get(t.get("fullyQualifiedName") or "", 0))
    dq_pass_rate = None
    pass_total = sum(test_status[f]["success"] for f in test_counts)
    fail_total = sum(test_status[f]["failed"] + test_status[f]["aborted"] for f in test_counts)
    if pass_total + fail_total:
        dq_pass_rate = round(pass_total / max(1, pass_total + fail_total) * 100, 1)

    # 6) Glossary terms (best-effort, full catalog) ------------------------
    await _emit(on_step, step_id="glossary", title="Sampling glossary terms…", status="start")
    glossary_terms: list[str] = []
    try:
        gt = await om.list_glossary_terms(limit=20)
        glossary_terms = [
            g.get("displayName") or g.get("name")
            for g in (gt.get("data") or [])
            if g.get("name")
        ][:8]
    except OMClientError:
        pass
    await _emit(on_step, step_id="glossary", title=f"Picked {len(glossary_terms)} glossary terms", status="ok")

    # 7) Compose briefing prompt -------------------------------------------
    await _emit(on_step, step_id="synth", title="Drafting briefing with gpt-4o…", status="start")
    top_summaries = [
        {
            "rank": bt.rank,
            "fqn": bt.fqn,
            "name": bt.name,
            "owner": bt.owner,
            "tier": bt.tier,
            "description": bt.description,
            "columns": bt.column_count,
            "rows": bt.row_count,
            "tests": bt.test_count,
            "url": bt.sandbox_url,
        }
        for bt in briefing_tables
    ]

    user_prompt = (
        f"Onboarding domain: `{target_fqn}` ({kind}).\n"
        f"Total tables in scope: {len(enriched)}; ranked top {len(briefing_tables)} below.\n"
        f"Distinct owners across all tables: {len(ownership_map)}.\n"
        f"Tables with at least one DQ test: {tested_count}.\n"
        f"DQ pass rate (where computable): {dq_pass_rate}%.\n"
        f"Glossary sample: {glossary_terms}.\n\n"
        f"Top tables (already ranked, JSON):\n{top_summaries}\n\n"
        "Write a 2-page markdown briefing for a new engineer joining this domain. "
        "Use exactly these section headings and include footnote markers `[^N]` "
        "for every factual claim about a specific table or owner:\n"
        "## Overview\n"
        "## Key Tables\n"
        "## Data Quality State\n"
        "## Glossary & Domain Concepts\n"
        "## Recommended Reading Order\n\n"
        "Footnote definitions go at the very bottom. Number them sequentially "
        "starting at [^1]. Use the URL provided in the JSON for each table. "
        "Do not invent table names, owners, or counts. If something is "
        "unknown (e.g. DQ pass rate is null), say so. Be concise and direct."
    )
    system_prompt = (
        "You are Lighthouse, writing onboarding briefings for data engineers. "
        "Output: clean markdown only. No preamble. Footnote every factual claim."
    )

    try:
        narrative = await llm.draft_text(
            system=system_prompt,
            user=user_prompt,
            model=llm.settings.openai_model_smart,  # gpt-4o
            max_tokens=1800,
            temperature=0.3,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("draft_failed", err=repr(exc))
        # Fallback: structured markdown with no LLM.
        lines = [
            f"## Overview\nThe `{target_fqn}` {kind} contains {len(enriched)} tables across {len(ownership_map)} owners.",
            "## Key Tables",
        ]
        for bt in briefing_tables:
            lines.append(
                f"- **{bt.name}** — owner: {bt.owner or '—'}, tier: {bt.tier or '—'} "
                f"({bt.column_count} cols, {bt.test_count} DQ tests) [^{bt.rank}]"
            )
        lines.append("## Data Quality State")
        lines.append(f"{tested_count} of {len(enriched)} tables have ≥1 DQ test. Pass rate: {dq_pass_rate}%.")
        lines.append("## Glossary & Domain Concepts")
        lines.append(", ".join(glossary_terms) if glossary_terms else "_No glossary terms sampled._")
        lines.append("## Recommended Reading Order")
        lines.append(
            "Start with the top tier-1 table, then walk to its lineage neighbours."
        )
        for bt in briefing_tables:
            lines.append(f"[^{bt.rank}]: [{bt.fqn}]({bt.sandbox_url})")
        narrative = "\n\n".join(lines)
    await _emit(on_step, step_id="synth", title="Briefing complete", status="ok")

    # 8) Build citations + result -----------------------------------------
    citations: list[Citation] = []
    citations.append(Citation(n=1, label=f"Domain: {target_fqn}", url=sb_url))
    for bt in briefing_tables:
        citations.append(
            Citation(n=bt.rank + 1, label=bt.fqn, url=bt.sandbox_url or sb_url)
        )

    summary = f"{len(enriched)} tables · {len(ownership_map)} owners · {tested_count} with DQ tests"

    return InvestigationResult(
        investigation_type="onboard",
        target_fqn=target_fqn,
        target_kind=kind,  # type: ignore[arg-type]
        summary=summary,
        narrative=narrative,
        confidence=("high" if briefing_tables else "low"),
        lineage=LineageGraph(),  # onboard doesn't use a graph
        briefing_tables=briefing_tables,
        citations=citations,
        sandbox_url=sb_url,
    )
