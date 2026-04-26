"""Common types + helpers shared by all three investigations."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any


OnStep = Callable[[Any], Awaitable[None]]  # actually Callable[[StepEvent], Awaitable[None]]


def ensure_callable(on_step: OnStep | None) -> OnStep:
    if on_step is not None:
        return on_step

    async def _noop(_step: Any) -> None:
        return None

    return _noop


def now_ms() -> int:
    return int(time.time() * 1000)


def ts_ms(seconds_ago: int) -> int:
    return now_ms() - seconds_ago * 1000


def span_ms_for_days(days: int) -> tuple[int, int]:
    end = now_ms()
    start = end - days * 86_400 * 1000
    return start, end


def fqn_to_id(fqn: str) -> str:
    """Stable, URL-safe id for graph nodes."""
    return fqn.replace(".", "__").replace("/", "_").replace('"', "")


def safe_get(d: dict[str, Any] | None, *path: str, default: Any = None) -> Any:
    cur: Any = d or {}
    for p in path:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(p)
        if cur is None:
            return default
    return cur


def first_owner_name(entity: dict[str, Any]) -> str | None:
    owners = entity.get("owners") or []
    if not owners:
        return None
    o = owners[0]
    return o.get("displayName") or o.get("name") or o.get("fullyQualifiedName")


def list_tag_fqns(entity: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for t in entity.get("tags") or []:
        fqn = t.get("tagFQN") or t.get("name")
        if fqn:
            out.append(fqn)
    return list(dict.fromkeys(out))  # de-dupe, preserve order


def tier_of(entity: dict[str, Any]) -> str | None:
    """OM stores tier as a tag with FQN like `Tier.Tier1`. Pick the first."""
    for t in list_tag_fqns(entity):
        if t.startswith("Tier.") or t.startswith("DataTier."):
            return t.split(".", 1)[-1]
    return None


def has_pii(entity: dict[str, Any]) -> bool:
    for t in list_tag_fqns(entity):
        upper = t.upper()
        if "PII" in upper or "SENSITIVE" in upper or "HIGHLY CONFIDENTIAL" in upper:
            # PII.None is explicitly "no PII"; treat it as not-PII.
            if upper.endswith(".NONE"):
                continue
            return True
    return False
