"""FastAPI app — investigation orchestrator + SSE reasoning trace."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Literal

import httpx
import structlog
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from . import demo_runner
from .config import get_settings
from .investigations import blast_radius, onboard_me, why_did_this_change
from .llm import LLMClient
from .models import HealAction, HealResult, InvestigationResult, StepEvent
from .om_client import OMAuthError, OMClient, OMClientError


log = structlog.get_logger("api")


# ---- in-memory investigation registry --------------------------------------

class _Run:
    def __init__(self, mode: str, investigation_type: str, target_fqn: str) -> None:
        self.id = uuid.uuid4().hex[:16]
        self.created_at = datetime.utcnow()
        self.mode = mode
        self.investigation_type = investigation_type
        self.target_fqn = target_fqn
        self.queue: asyncio.Queue[StepEvent | None] = asyncio.Queue()
        self.result: InvestigationResult | None = None
        self.error: str | None = None
        self.task: asyncio.Task | None = None
        self.finished = asyncio.Event()


_RUNS: dict[str, _Run] = {}


# ---- lifespan: spin up shared OMClient + LLMClient -------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    app.state.om = OMClient(settings)
    await app.state.om.start()
    app.state.llm = LLMClient()
    log.info(
        "lifespan_started",
        om_token_present=settings.has_om_token,
        openai_key_present=settings.has_openai_key,
    )
    try:
        yield
    finally:
        await app.state.om.aclose()


app = FastAPI(title="Lighthouse Backend", version="0.1.0", lifespan=lifespan)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        f"http://localhost:{settings.frontend_port}",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- request/response schemas ----------------------------------------------


class InvestigateRequest(BaseModel):
    type: Literal["why-change", "blast-radius", "onboard"]
    entity_fqn: str
    mode: Literal["live", "demo"] = "live"
    scenario_id: str | None = None  # required if mode=demo


class InvestigateResponse(BaseModel):
    investigation_id: str


class HealthResponse(BaseModel):
    ok: bool
    om_ok: bool
    om_version: str | None = None
    om_error: str | None = None
    openai_present: bool
    cache_size: int


class SearchHit(BaseModel):
    fqn: str
    name: str
    entity_type: str
    service: str | None = None
    description: str | None = None
    sandbox_url: str | None = None


class SearchResponse(BaseModel):
    hits: list[SearchHit]


# ---- helpers ---------------------------------------------------------------


_INVESTIGATIONS = {
    "why-change": why_did_this_change.run,
    "blast-radius": blast_radius.run,
    "onboard": onboard_me.run,
}


async def _run_live(run: _Run) -> None:
    om: OMClient = app.state.om
    llm: LLMClient = app.state.llm

    async def on_step(step: StepEvent) -> None:
        await run.queue.put(step)

    runner = _INVESTIGATIONS[run.investigation_type]
    try:
        result = await runner(run.target_fqn, on_step, om, llm)
        run.result = result
    except Exception as exc:  # noqa: BLE001
        log.exception("investigation_failed", err=repr(exc))
        run.error = repr(exc)
        await run.queue.put(
            StepEvent(
                step_id="error",
                title=f"Investigation failed: {exc}",
                status="error",
            )
        )
    finally:
        await run.queue.put(None)
        run.finished.set()


async def _run_demo(run: _Run) -> None:
    if not run.target_fqn:  # target_fqn carries scenario_id in demo mode
        run.error = "demo mode requires a scenario_id"
        await run.queue.put(None)
        run.finished.set()
        return
    try:
        async for ev in demo_runner.replay(run.target_fqn):
            await run.queue.put(ev)
        run.result = demo_runner.load_result(run.target_fqn)
    except Exception as exc:  # noqa: BLE001
        log.exception("demo_replay_failed", err=repr(exc))
        run.error = repr(exc)
        await run.queue.put(
            StepEvent(step_id="error", title=f"Demo replay failed: {exc}", status="error")
        )
    finally:
        await run.queue.put(None)
        run.finished.set()


# ---- endpoints -------------------------------------------------------------


@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    om: OMClient = app.state.om
    om_ok = False
    om_version = None
    om_err = None
    try:
        v = await om.system_version()
        om_ok = True
        om_version = v.get("version")
    except Exception as exc:  # noqa: BLE001
        om_err = repr(exc)
    from . import cache as om_cache

    return HealthResponse(
        ok=om_ok and settings.has_openai_key,
        om_ok=om_ok,
        om_version=om_version,
        om_error=om_err,
        openai_present=settings.has_openai_key,
        cache_size=om_cache.stats()["size"],
    )


@app.get("/api/search", response_model=SearchResponse)
async def search(q: str, size: int = 12) -> SearchResponse:
    om: OMClient = app.state.om
    indices_for_kind = {
        "table": "table_search_index",
        "database": "database_search_index",
        "schema": "database_schema_search_index",
    }
    hits: list[SearchHit] = []
    if not q.strip():
        return SearchResponse(hits=[])
    # Multi-index: tables (primary) + databases / schemas for onboard target picker.
    for kind, index in indices_for_kind.items():
        try:
            r = await om.search(q, index=index, size=size)
        except Exception:  # noqa: BLE001
            continue
        for h in r.get("hits", {}).get("hits", []):
            src = h.get("_source", {})
            fqn = src.get("fullyQualifiedName")
            if not fqn:
                continue
            if kind == "table":
                url = om.ui_url_for_table(fqn)
            elif kind == "database":
                url = om.ui_url_for_database(fqn)
            else:
                url = om.ui_url_for_schema(fqn)
            hits.append(
                SearchHit(
                    fqn=fqn,
                    name=src.get("name") or fqn.split(".")[-1],
                    entity_type=kind,
                    service=(src.get("service") or {}).get("name") if isinstance(src.get("service"), dict) else src.get("service"),
                    description=(src.get("description") or "")[:200] or None,
                    sandbox_url=url,
                )
            )
    # De-dupe on fqn, keep first
    seen: set[str] = set()
    deduped: list[SearchHit] = []
    for h in hits:
        if h.fqn in seen:
            continue
        seen.add(h.fqn)
        deduped.append(h)
    return SearchResponse(hits=deduped[: max(size, 12)])


@app.get("/api/scenarios")
async def scenarios() -> list[dict[str, Any]]:
    return demo_runner.list_scenarios()


@app.post("/api/investigate", response_model=InvestigateResponse)
async def start_investigation(req: InvestigateRequest) -> InvestigateResponse:
    if req.mode == "live":
        if not settings.has_om_token:
            raise HTTPException(400, "OM_SANDBOX_TOKEN missing — set it in .env or use mode=demo")
        if not settings.has_openai_key:
            raise HTTPException(400, "OPENAI_API_KEY missing — set it in .env or use mode=demo")
        if not req.entity_fqn:
            raise HTTPException(400, "entity_fqn is required for live mode")
        run = _Run(req.mode, req.type, req.entity_fqn)
        run.task = asyncio.create_task(_run_live(run))
    else:
        scenario_id = req.scenario_id or req.entity_fqn
        if not scenario_id:
            raise HTTPException(400, "scenario_id is required for demo mode")
        run = _Run(req.mode, req.type, scenario_id)
        run.task = asyncio.create_task(_run_demo(run))
    _RUNS[run.id] = run
    return InvestigateResponse(investigation_id=run.id)


@app.get("/api/investigate/{run_id}/stream")
async def stream(run_id: str) -> EventSourceResponse:
    run = _RUNS.get(run_id)
    if not run:
        raise HTTPException(404, "investigation not found")

    async def event_gen():
        # immediate "open" ping so EventSource knows we're alive
        yield {"event": "open", "data": json.dumps({"id": run.id, "mode": run.mode})}
        while True:
            ev = await run.queue.get()
            if ev is None:
                if run.error:
                    yield {"event": "error", "data": json.dumps({"message": run.error})}
                yield {
                    "event": "complete",
                    "data": json.dumps({"investigation_id": run.id}),
                }
                return
            yield {
                "event": "step",
                "id": ev.step_id,
                "data": json.dumps(ev.model_dump(mode="json")),
            }

    return EventSourceResponse(event_gen())


_ALLOWED_HEAL_TAGS = {
    "GovernanceStatus.In-Transition",
    "GovernanceStatus.Un-Governed",
    "Certification.Bronze",
}


@app.post("/api/heal/execute", response_model=HealResult)
async def heal_execute(action: HealAction) -> HealResult:
    """Execute a previously-suggested catalog-level remediation against the
    OpenMetadata sandbox. Only the four `kind`s defined on `HealAction` are
    routed; everything else returns 400. The frontend gates this behind an
    explicit user click — Lighthouse never auto-executes."""

    if not settings.has_om_token:
        raise HTTPException(400, "OM_SANDBOX_TOKEN missing — cannot execute writes")
    om: OMClient = app.state.om

    try:
        if action.kind == "trigger-pipeline":
            r = await om.trigger_ingestion(action.target_id)
            reason = (r.get("reason") if isinstance(r, dict) else None) or str(r)[:240]
            return HealResult(
                ok=True,
                message=f"Triggered ingestion pipeline `{action.target_label}`.",
                evidence={"response": reason[:240]},
            )

        if action.kind == "tag-suspect":
            tag = action.params.get("tag_fqn")
            if tag not in _ALLOWED_HEAL_TAGS:
                raise HTTPException(400, f"tag {tag!r} not in allowlist")
            entity_fqn = action.params.get("entity_fqn") or action.target_label
            r = await om.add_tag_to_table(action.target_id, tag)
            return HealResult(
                ok=True,
                message=f"Tagged `{action.target_label}` with `{tag}`.",
                evidence={"version": r.get("version"), "updatedBy": r.get("updatedBy")},
                sandbox_url=om.ui_url_for_table(entity_fqn) if entity_fqn else None,
            )

        if action.kind == "announce-investigation":
            about = action.params.get("about") or f"<#E::table::{action.target_label}>"
            message = action.params.get("message") or "Lighthouse investigation"
            from_user = "kellamanikant"  # the token's user; OM rejects mismatched 'from'
            r = await om.post_announcement(about, message, from_user, ttl_seconds=3600)
            return HealResult(
                ok=True,
                message=f"Announcement posted on `{action.target_label}` (1h TTL).",
                evidence={"thread_id": r.get("id")},
                sandbox_url=om.ui_url_for_table(action.target_id) if action.target_kind == "table" else None,
            )

        if action.kind == "mark-dq-rerun":
            status = action.params.get("status", "Queued")
            result_text = action.params.get("result", "Lighthouse: queued for rerun")
            r = await om.post_test_result(action.target_id, status, result_text)
            return HealResult(
                ok=True,
                message=f"DQ test `{action.target_label}` marked `{status}`.",
                evidence={"result_id": r.get("id"), "status": r.get("testCaseStatus")},
            )

        raise HTTPException(400, f"unknown heal kind: {action.kind}")

    except OMAuthError as exc:
        return HealResult(ok=False, message=f"Forbidden by sandbox policy: {exc}")
    except OMClientError as exc:
        return HealResult(ok=False, message=f"OpenMetadata error: {exc}")


@app.get("/api/investigate/{run_id}/result", response_model=InvestigationResult)
async def result(run_id: str) -> InvestigationResult:
    run = _RUNS.get(run_id)
    if not run:
        raise HTTPException(404, "investigation not found")
    if not run.finished.is_set():
        # Wait briefly to give the runner a chance to finish; otherwise return 425.
        try:
            await asyncio.wait_for(run.finished.wait(), timeout=60.0)
        except asyncio.TimeoutError:
            raise HTTPException(425, "investigation still running") from None
    if run.error and run.result is None:
        raise HTTPException(500, run.error)
    assert run.result is not None
    return run.result
