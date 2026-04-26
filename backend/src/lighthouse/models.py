"""Pydantic v2 models — every I/O boundary uses these."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# ---- streaming / step events ------------------------------------------------


StepStatus = Literal["start", "progress", "ok", "warn", "error"]


class StepEvent(BaseModel):
    """A single point in the reasoning trace."""

    model_config = ConfigDict(populate_by_name=True)

    step_id: str
    title: str
    detail: str | None = None
    status: StepStatus = "progress"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    payload: dict[str, Any] | None = None


# ---- lineage graph (frontend-friendly) -------------------------------------


class LineageNode(BaseModel):
    id: str
    fqn: str
    name: str
    entity_type: str = "table"
    service: str | None = None
    database: str | None = None
    schema_name: str | None = Field(default=None, alias="schema")
    owner: str | None = None
    tier: str | None = None
    tags: list[str] = []
    suspect: bool = False
    criticality: Literal["critical", "important", "normal"] | None = None
    is_target: bool = False
    sandbox_url: str | None = None
    depth: int = 0


class LineageEdge(BaseModel):
    id: str
    source: str
    target: str
    suspect: bool = False
    label: str | None = None


class LineageGraph(BaseModel):
    nodes: list[LineageNode] = []
    edges: list[LineageEdge] = []


# ---- result cards ----------------------------------------------------------


class CauseCard(BaseModel):
    rank: int
    fqn: str
    name: str
    hop_distance: int
    score: float
    evidence: str
    explanation: str
    sandbox_url: str | None = None


class OwnerNotification(BaseModel):
    owner: str  # username or display name
    email: str | None = None
    impacted_entities: list[str]
    criticality: Literal["critical", "important", "normal"]
    sandbox_url: str | None = None


class ImpactItem(BaseModel):
    fqn: str
    name: str
    entity_type: str = "table"
    criticality: Literal["critical", "important", "normal"]
    owner: str | None = None
    tier: str | None = None
    tags: list[str] = []
    sandbox_url: str | None = None


class BriefingTable(BaseModel):
    rank: int
    fqn: str
    name: str
    score: float
    owner: str | None = None
    tier: str | None = None
    description: str | None = None
    column_count: int | None = None
    row_count: int | None = None
    test_count: int = 0
    sandbox_url: str | None = None


class Citation(BaseModel):
    n: int  # footnote number
    label: str
    url: str


# ---- the unified result envelope -------------------------------------------


InvestigationType = Literal["why-change", "blast-radius", "onboard"]


HealKind = Literal["trigger-pipeline", "tag-suspect", "announce-investigation", "mark-dq-rerun"]


class HealAction(BaseModel):
    """A suggested catalog-level remediation. Read-only until the user clicks
    Execute, at which point Lighthouse posts a write to the OpenMetadata
    sandbox. Writes are scoped to the four kinds defined here — no other
    write paths are exposed."""

    id: str
    kind: HealKind
    title: str
    description: str
    target_label: str  # display name e.g. "dim_customers"
    target_id: str  # entity id, pipeline id, or test FQN — kind decides
    target_kind: Literal["table", "column", "ingestionPipeline", "testCase"]
    risk: Literal["low", "medium"] = "low"
    params: dict[str, Any] = {}


class HealResult(BaseModel):
    ok: bool
    message: str
    evidence: dict[str, Any] = {}
    sandbox_url: str | None = None


class InvestigationResult(BaseModel):
    investigation_type: InvestigationType
    target_fqn: str
    target_kind: Literal["table", "database", "databaseSchema"] = "table"
    summary: str
    narrative: str  # markdown
    confidence: Literal["high", "medium", "low"] = "medium"
    lineage: LineageGraph = Field(default_factory=LineageGraph)
    cause_cards: list[CauseCard] = []
    impact_items: list[ImpactItem] = []
    notifications: list[OwnerNotification] = []
    briefing_tables: list[BriefingTable] = []
    heal_actions: list[HealAction] = []
    citations: list[Citation] = []
    sandbox_url: str
    generated_at: datetime = Field(default_factory=datetime.utcnow)
