"""Explore the sandbox and pick the three demo entities.

For each search term, fetch a handful of candidate tables and count
upstream + downstream lineage at depth 3. Pick:

  * `why-change`  → table with the richest upstream lineage
  * `blast-radius` → table with the richest downstream lineage
  * `onboard-me`   → schema with the most tables (and ideally with owners)

Saves raw responses to demo_mode/fixtures/raw_exploration/, prints a summary,
and appends the chosen entities to DECISIONS.md.

Run:  cd backend && uv run python scripts/explore_sandbox.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from lighthouse.om_client import OMClient, OMClientError


REPO = Path(__file__).resolve().parents[2]
RAW = REPO / "demo_mode" / "fixtures" / "raw_exploration"
RAW.mkdir(parents=True, exist_ok=True)
DECISIONS = REPO / "DECISIONS.md"

SEARCH_TERMS = ["order", "customer", "revenue", "payment", "product", "fact", "dim"]


def _save(name: str, payload: Any) -> None:
    p = RAW / f"{name}.json"
    p.write_text(json.dumps(payload, indent=2, default=str))


def _count_lineage(lineage: dict[str, Any]) -> tuple[int, int]:
    """Returns (upstream_edges, downstream_edges)."""
    up = lineage.get("upstreamEdges") or []
    down = lineage.get("downstreamEdges") or []
    return len(up), len(down)


async def _gather_table_candidates(
    om: OMClient, terms: list[str], per_term: int = 6
) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for term in terms:
        try:
            r = await om.search(term, size=per_term)
        except OMClientError as exc:
            print(f"  search '{term}' failed: {exc!r}")
            continue
        hits = r.get("hits", {}).get("hits", [])
        for h in hits:
            src = h.get("_source", {})
            fqn = src.get("fullyQualifiedName")
            if not fqn or src.get("entityType") != "table":
                continue
            if fqn in seen:
                continue
            seen[fqn] = {
                "fqn": fqn,
                "name": src.get("name"),
                "service": src.get("service", {}).get("name"),
                "database": (src.get("database") or {}).get("name"),
                "schema": (src.get("databaseSchema") or {}).get("name"),
                "owners": [o.get("name") for o in src.get("owners") or []],
                "tier": (src.get("tier") or {}).get("name"),
                "tags": [t.get("tagFQN") for t in src.get("tags") or []],
                "rowCount": (src.get("profile") or {}).get("rowCount"),
            }
    return list(seen.values())


async def _enrich_with_lineage(om: OMClient, candidates: list[dict[str, Any]]) -> None:
    for c in candidates:
        try:
            lineage = await om.get_lineage("table", c["fqn"], 3, 3)
        except OMClientError as exc:
            c["upstream"], c["downstream"], c["lineage_error"] = 0, 0, repr(exc)
            continue
        u, d = _count_lineage(lineage)
        c["upstream"] = u
        c["downstream"] = d
        _save(f"lineage__{c['fqn'].replace('.', '_').replace('/', '_')}", lineage)


async def _gather_schema_candidates(om: OMClient) -> list[dict[str, Any]]:
    """Find schemas with the most tables."""
    out: list[dict[str, Any]] = []
    try:
        dbs = await om.list_databases(limit=30, fields="owners,tags")
    except OMClientError as exc:
        print(f"  list_databases failed: {exc!r}")
        return out
    for db in dbs.get("data", []):
        db_fqn = db.get("fullyQualifiedName")
        if not db_fqn:
            continue
        try:
            schemas = await om.list_database_schemas(db_fqn, limit=50, fields="owners,tags")
        except OMClientError:
            continue
        for s in schemas.get("data", []):
            schema_fqn = s.get("fullyQualifiedName")
            if not schema_fqn:
                continue
            try:
                tables = await om.list_schema_tables(schema_fqn, limit=200)
            except OMClientError:
                continue
            n = len(tables.get("data", []))
            owners = [o.get("name") for o in s.get("owners") or []]
            out.append(
                {
                    "fqn": schema_fqn,
                    "database": db_fqn,
                    "name": s.get("name"),
                    "table_count": n,
                    "owners": owners,
                }
            )
    return out


def _summarize(label: str, items: list[dict[str, Any]], key: str, top: int = 8) -> None:
    items_s = sorted(items, key=lambda x: x.get(key) or 0, reverse=True)
    print(f"\n=== {label} (top {min(top, len(items_s))} by {key}) ===")
    for c in items_s[:top]:
        marker = ""
        if c.get("upstream") is not None:
            marker = f"  up={c['upstream']:>3}  down={c['downstream']:>3}"
        elif c.get("table_count") is not None:
            marker = f"  tables={c['table_count']:>4}"
        print(f"  {c['fqn']!s:<90}{marker}")


def _record_decisions(by_label: dict[str, dict[str, Any]]) -> None:
    block = ["", "## Chosen demo entities", ""]
    for label, ent in by_label.items():
        block.append(f"### {label}")
        block.append("")
        for k, v in ent.items():
            if v in (None, "", [], {}):
                continue
            if isinstance(v, list):
                v = ", ".join(map(str, v))
            block.append(f"- **{k}**: `{v}`")
        block.append("")
    text = DECISIONS.read_text()
    marker = "## Chosen demo entities"
    if marker in text:
        idx = text.index(marker)
        text = text[:idx].rstrip() + "\n"
    text = text.rstrip() + "\n" + "\n".join(block) + "\n"
    DECISIONS.write_text(text)


async def main() -> int:
    async with OMClient() as om:
        print("==> Searching candidate tables for richest lineage…")
        cand = await _gather_table_candidates(om, SEARCH_TERMS, per_term=6)
        print(f"   {len(cand)} unique table candidates")
        await _enrich_with_lineage(om, cand)
        _save("table_candidates", cand)

        # Filter out anomaly rows that errored.
        good = [c for c in cand if "lineage_error" not in c]
        _summarize("Tables ranked by upstream lineage", good, "upstream", top=10)
        _summarize("Tables ranked by downstream lineage", good, "downstream", top=10)

        if not good:
            print("ERROR: no usable table candidates with lineage info")
            return 1

        # Choose: prefer rich both-sides for why-change, rich downstream for blast.
        why = max(good, key=lambda c: (c.get("upstream", 0) * 2 + c.get("downstream", 0)))
        blast = max(good, key=lambda c: (c.get("downstream", 0) * 2 + c.get("upstream", 0)))

        print("\n==> Searching candidate schemas for onboarding…")
        schemas = await _gather_schema_candidates(om)
        _save("schema_candidates", schemas)
        # Prefer a schema with owners and >= 4 tables; tiebreak by table count.
        scored = [
            s for s in schemas if s["table_count"] >= 4 and s["table_count"] <= 60
        ]
        scored.sort(
            key=lambda s: (1 if s["owners"] else 0, s["table_count"]),
            reverse=True,
        )
        if not scored:
            scored = sorted(schemas, key=lambda s: s["table_count"], reverse=True)
        _summarize("Schemas ranked by table count", scored, "table_count", top=10)
        onboard = scored[0] if scored else {}

        print("\n==> Chosen demo entities")
        print(f"  why-change   → {why['fqn']}  (up={why.get('upstream')}, down={why.get('downstream')})")
        print(f"  blast-radius → {blast['fqn']}  (up={blast.get('upstream')}, down={blast.get('downstream')})")
        print(f"  onboard-me   → {onboard.get('fqn','<none>')}  (tables={onboard.get('table_count')})")

        _record_decisions(
            {
                "Why-did-this-change": why,
                "Blast-radius": blast,
                "Onboard-me": onboard,
            }
        )
        print(f"\nDECISIONS.md updated. Raw fixtures saved under {RAW}")
        return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
