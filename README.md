# Lighthouse

**A visual diagnostic console for OpenMetadata.**
The lineage graph IS the answer — highlighted, ranked, and footnoted with clickable sandbox URLs. Diagnose AND act, from the same console.

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab.svg)](https://www.python.org/)
[![Node 20+](https://img.shields.io/badge/Node-20%2B-339933.svg)](https://nodejs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-async-009688.svg)](https://fastapi.tiangolo.com/)
[![Next.js 14](https://img.shields.io/badge/Next.js-14-000000.svg)](https://nextjs.org/)
[![OpenMetadata](https://img.shields.io/badge/OpenMetadata-1.12-25b390.svg)](https://open-metadata.org/)

Built for the **WeMakeDevs × OpenMetadata Hackathon (April 2026)**.

---

## TL;DR

Three questions every data team asks every week — *Why did this metric drift? What breaks if I change this table? Onboard me to a new domain?* — currently take about an hour each. Lighthouse answers all three in **under thirty seconds** by treating the OpenMetadata lineage graph as the primary output, not a side panel. After diagnosing, it surfaces **one-click remediation** buttons that write back to OpenMetadata: re-trigger an Airflow ingestion DAG, tag a suspect entity, post an investigation announcement, or queue a data-quality rerun. Read-only by default; writes are scoped to four endpoints and gated behind explicit user clicks.

---

## Screenshots

All four are real captures from the running app against the live `sandbox.open-metadata.org` deployment.

| Investigation | Screenshot |
|---|---|
| **Home** — investigation chooser, mode toggle, sandbox health indicator | [`demo_mode/screenshots/home.png`](demo_mode/screenshots/home.png) |
| **Why did this change?** — lineage graph with suspect path animated red, ranked-cause cards, Suggested Actions panel | [`demo_mode/screenshots/why_change.png`](demo_mode/screenshots/why_change.png) |
| **What breaks if I change this?** — downstream lineage colored by criticality, owners-to-notify list, Slack-ready announcement | [`demo_mode/screenshots/blast_radius.png`](demo_mode/screenshots/blast_radius.png) |
| **Onboard me to this domain** — ranked tables, footnoted briefing, sticky sidebar TOC | [`demo_mode/screenshots/onboard.png`](demo_mode/screenshots/onboard.png) |

---

## The problem

Three workflows every data team runs every week. Each costs about an hour today.

1. **Why did this metric drift this week?** — Slack archaeology across owners, dashboards, dbt models, and warehouse query history.
2. **What breaks if I change this fact table?** — manual blast-radius spreadsheets, owner-by-owner Jira tagging, ad-hoc downstream tracing.
3. **Onboard me to this domain — what's actually here?** — tribal-knowledge tour from a senior engineer who happens to be free that afternoon.

OpenMetadata has all the data already — lineage, profiling, DQ test status, tags, tiers, ownership, glossary terms, classification. The gap isn't *data*, it's *workflow*: there is no single console that takes a question and returns the answer with provenance.

## What Lighthouse does

| Investigation | What you give it | What it returns |
|---|---|---|
| **Why did this change?** | A column or table FQN | A **lineage graph** with the suspect upstream path animated red, **ranked cause cards** bound to graph nodes (`recency × DQ severity × 1/hop` scoring), an `gpt-4o` JSON-mode synthesis of the narrative with confidence rating, and **6 one-click Suggested Actions** to remediate. |
| **What breaks if I change this?** | An entity FQN | A **downstream lineage graph** colored by criticality (Tier1 / PII = red, owned = amber, otherwise green), an **owners-to-notify** list grouped by criticality, and a **copy-paste Slack-ready announcement** drafted by `gpt-4o-mini`. |
| **Onboard me to this domain** | A database or schema FQN | A **2-page markdown briefing** with five sections (Overview, Key Tables, Data Quality State, Glossary & Domain Concepts, Recommended Reading Order), every factual claim **footnoted** with a clickable link to the live OpenMetadata sandbox page. |

Plus a **Suggested Actions panel** on every why-change result that converts the diagnosis into one-click writes back to OpenMetadata. See [§ One-click remediation](#one-click-remediation).

---

## Quickstart

```bash
git clone <this repo>
cd lighthouse
cp .env.example .env             # paste OPENAI_API_KEY + OM_SANDBOX_TOKEN
make install                     # uv sync (Python) + pnpm install (Node)
make smoke                       # verifies the sandbox token + OpenAI key
make dev                         # backend on :8000, frontend on :3000
```

Open <http://localhost:3000>. Toggle **Demo** mode if you don't have a sandbox token — captured fixtures replay with original timing.

---

## Setup (detailed)

### Prerequisites

| Tool | Version | Why |
|---|---|---|
| Python | 3.11+ | Backend runtime (3.14 also works) |
| Node | 20+ | Frontend runtime |
| [`uv`](https://docs.astral.sh/uv/) | 0.5+ | Python package manager — `brew install uv` |
| [`pnpm`](https://pnpm.io/) | 10+ | Node package manager — `brew install pnpm` |
| GNU `make` | 3.81+ | Workflow runner — pre-installed on macOS/Linux |

### 1. Clone and configure

```bash
git clone <this repo>
cd lighthouse
cp .env.example .env
```

### 2. Get an OpenMetadata sandbox token

1. Open <https://sandbox.open-metadata.org> and sign in (Google OAuth works).
2. Click your avatar (top-right) → **Settings** → **Users → your user → Personal Access Tokens**.
3. Click **Generate Token**, pick a 7-day expiry, copy the JWT (`eyJ...`).
4. Paste into `.env` as `OM_SANDBOX_TOKEN=eyJ...`.

Verify:

```bash
curl -sf -H "Authorization: Bearer $OM_SANDBOX_TOKEN" \
  https://sandbox.open-metadata.org/api/v1/system/version
# → {"version":"1.12.x", ...}
```

> The sandbox is **shared** and Lighthouse treats it as **read-only by default**. The four write paths (see [§ One-click remediation](#one-click-remediation)) only fire when you explicitly click an Execute button in the UI.

### 3. Get an OpenAI API key

1. Visit <https://platform.openai.com/api-keys> and create a key.
2. Paste into `.env` as `OPENAI_API_KEY=sk-...`.

Lighthouse uses **`gpt-4o`** for the final per-investigation synthesis (JSON mode, schema-bound) and **`gpt-4o-mini`** for cheap drafting tasks like the Slack message. Estimated cost per full demo run: **under $0.10**.

### 4. Install + run

```bash
make install        # uv sync + pnpm install
make smoke          # verifies sandbox + OpenAI from the backend
make dev            # boots backend (:8000) + frontend (:3000) concurrently
```

Open <http://localhost:3000>. The header dot is green when the sandbox is reachable.

### 5. (Optional) Capture / re-capture demo fixtures

Demo mode replays the captured `StepEvent` sequences and final `InvestigationResult` JSON for each scenario. To regenerate them against the current sandbox state:

```bash
make capture-fixtures
```

### Troubleshooting

| Problem | Fix |
|---|---|
| `make smoke` returns 401 | Token expired; re-mint per step 2 |
| Header dot turns red mid-session | Sandbox is throttling — flip to **Demo** mode |
| Port 3000 / 8000 in use | Set `LIGHTHOUSE_FRONTEND_PORT` / `LIGHTHOUSE_BACKEND_PORT` in `.env` |
| `uv sync` fails on macOS | `brew upgrade uv && uv venv && uv sync --extra dev` |

Full reproducibility: see [SETUP.md](SETUP.md).

---

## Architecture

```mermaid
flowchart LR
  subgraph Browser["Browser · Next.js 14"]
    Pages["App Router pages<br/>· Home (entity picker, mode toggle)<br/>· /investigate/[id] (graph + trace + result)"]
    Components["@xyflow/react · ReasoningTrace · ResultPanels · HealActions"]
    APIWrap["lib/api.ts (fetch + EventSource SSE)"]
    Pages --> Components
    Pages --> APIWrap
  end

  subgraph Backend["Backend · FastAPI · async Python 3.11"]
    Endpoints["/api/health · /api/search<br/>/api/scenarios<br/>/api/investigate · /api/heal/execute"]
    Investigations["investigations/<br/>· why_did_this_change.py<br/>· blast_radius.py<br/>· onboard_me.py<br/>· heal.py (suggests 4 action kinds)"]
    OM["om_client.OMClient<br/>(httpx async + diskcache 1h TTL + tenacity retry)"]
    LLM["llm.LLMClient<br/>(OpenAI async)"]
    Demo["demo_runner.replay()<br/>(captured StepEvents + result.json)"]
    SSE(["sse-starlette<br/>StepEvent stream"])
    Endpoints --> Investigations
    Endpoints -.demo mode.-> Demo
    Endpoints --> SSE
    Investigations --> OM
    Investigations --> LLM
  end

  Sandbox["sandbox.open-metadata.org/api/v1<br/>(11 read paths · 4 scoped writes)"]
  OpenAI["api.openai.com<br/>(gpt-4o · gpt-4o-mini)"]

  APIWrap <-->|REST + SSE| Endpoints
  OM -->|GET reads · 4 scoped writes| Sandbox
  LLM --> OpenAI
```

### Component breakdown

**Backend** ([`backend/src/lighthouse/`](backend/src/lighthouse/) — 15 modules, ~2,800 LOC):

- [`config.py`](backend/src/lighthouse/config.py) — `pydantic-settings` env loader, secrets via `SecretStr`.
- [`om_client.py`](backend/src/lighthouse/om_client.py) — async `httpx` wrapper. Each method comments the exact path. 1-hour `diskcache` keyed by `(path, sorted params)`. 3-attempt exponential backoff via `tenacity`. Typed errors (`OMAuthError`, `OMNotFoundError`, `OMRateLimitError`, `OMUpstreamError`).
- [`cache.py`](backend/src/lighthouse/cache.py) — disk cache helpers, deterministic keys.
- [`models.py`](backend/src/lighthouse/models.py) — Pydantic v2 models for every I/O boundary: `StepEvent`, `LineageGraph`, `CauseCard`, `OwnerNotification`, `BriefingTable`, `HealAction`, `HealResult`, `InvestigationResult`.
- [`llm.py`](backend/src/lighthouse/llm.py) — OpenAI async client. `synth_json` uses `response_format={"type": "json_object"}` for schema-bound outputs; `draft_text` for cheap drafting.
- [`streaming.py`](backend/src/lighthouse/streaming.py) — SSE event helpers.
- [`investigations/why_did_this_change.py`](backend/src/lighthouse/investigations/why_did_this_change.py) — upstream lineage walk, profile + DQ enrichment, `recency × severity × 1/hop` scoring, gpt-4o synthesis, suspect path reconstruction.
- [`investigations/blast_radius.py`](backend/src/lighthouse/investigations/blast_radius.py) — downstream walk, criticality classifier, owner grouping, gpt-4o-mini Slack draft.
- [`investigations/onboard_me.py`](backend/src/lighthouse/investigations/onboard_me.py) — schema/database table discovery, importance scorer, gpt-4o briefing with footnote citations.
- [`investigations/heal.py`](backend/src/lighthouse/investigations/heal.py) — synthesizes 1–6 `HealAction` suggestions per why-change result.
- [`demo_runner.py`](backend/src/lighthouse/demo_runner.py) — replays captured fixtures with original timing for offline demos.
- [`main.py`](backend/src/lighthouse/main.py) — FastAPI app: 7 routes, lifespan-managed shared `OMClient` + `LLMClient`, in-memory investigation registry feeding SSE.

**Frontend** ([`frontend/src/`](frontend/src/) — 14 components/pages, ~2,000 LOC):

- [`app/page.tsx`](frontend/src/app/page.tsx) — landing page; investigation chooser; entity picker / scenario picker.
- [`app/investigate/[id]/page.tsx`](frontend/src/app/investigate/[id]/page.tsx) — investigation page; sticky reasoning-trace rail; lineage graph + result panel.
- [`components/LineageGraph.tsx`](frontend/src/components/LineageGraph.tsx) — `@xyflow/react` with custom node renderer (criticality dots, suspect ring, target ring, owner initials), animated red dashed suspect edges, click-to-open detail drawer.
- [`components/ReasoningTrace.tsx`](frontend/src/components/ReasoningTrace.tsx) — live SSE-driven trace; resolves spinning rows once their terminal event arrives.
- [`components/ResultPanels.tsx`](frontend/src/components/ResultPanels.tsx) — three distinct panels for the three investigations.
- [`components/HealActions.tsx`](frontend/src/components/HealActions.tsx) — Suggested Actions UI with inline Execute / spinner / success / evidence rendering.
- [`components/EntityPicker.tsx`](frontend/src/components/EntityPicker.tsx) — debounced multi-index search.
- [`components/ModeToggle.tsx`](frontend/src/components/ModeToggle.tsx) — Live ↔ Demo with sandbox health dot.
- [`lib/api.ts`](frontend/src/lib/api.ts) — fetch + `EventSource` wrapper.
- [`lib/types.ts`](frontend/src/lib/types.ts) — TS types mirroring the Pydantic models.

---

## How the solution works (technical depth)

### 1. The investigation pipeline

Every investigation is a function with the signature:

```python
async def run(
    target_fqn: str,
    on_step: Callable[[StepEvent], Awaitable[None]],
    om: OMClient,
    llm: LLMClient,
) -> InvestigationResult: ...
```

Each step emits a `StepEvent` to the `on_step` callback **as it happens**. The FastAPI route puts each event onto an `asyncio.Queue`; the SSE endpoint drains the queue. Result: the frontend's reasoning trace is wired to the actual backend execution path — no fake animations, no polling.

### 2. Why-change scoring

Every potential cause is scored as:

```
score  =  recency_weight (exp decay over 14d window)
       ×  severity        (1.0 for DQ Failed, 0.9 Aborted, 0.5 No-result, 0.0 Pass)
       ×  1 / (hop_distance + 1)
```

Hop distance is computed via BFS over upstream edges from the target. The top-ranked cause's path is reconstructed via predecessor tracking and used to flag `suspect: true` on graph nodes/edges.

### 3. LLM synthesis (schema-bound)

`gpt-4o` is invoked with `response_format={"type": "json_object"}` and a strict prompt schema:

```json
{
  "headline": "string (<90 chars)",
  "confidence": "high|medium|low",
  "narrative": "markdown, 2-3 paragraphs",
  "ranked_causes": [{"rank": 1, "fqn": "...", "evidence": "...", "explanation": "..."}]
}
```

The prompt forbids fabrication ("Be honest: if no profile data was found, say the analysis is based on DQ status + lineage structure only. Do not fabricate numbers."), and the system honestly reports gaps in the resulting narrative.

### 4. Lineage graph rendering

`@xyflow/react` with a custom layered layout:

- BFS from the target both upstream (negative columns) and downstream (positive columns).
- Nodes within a layer stack vertically by `(is_target ? -1 : name)`.
- Edges use `smoothstep` connector type.
- Suspect edges get a CSS class with `stroke-dasharray: 6 4` and a `lh-dash` keyframe animation that scrolls the dash offset by 20px every 1.2s, plus a 4px red `drop-shadow` glow.
- The custom node renderer surfaces criticality, tier, owner initials, suspect/target borders, and a click-to-open detail drawer with the full FQN, tags, and "Open in Sandbox" link.

### 5. Server-Sent Events (real-time trace)

- `POST /api/investigate` registers a `_Run` with an `asyncio.Queue` of `StepEvent`s.
- `GET /api/investigate/{id}/stream` returns an `EventSourceResponse` that `await queue.get()`s in a loop, emitting one named event per step (`event: step`, `event: complete`, `event: error`).
- Frontend uses `new EventSource(...)` plus typed listeners — no custom transport.

### 6. Aggressive caching

- `diskcache` keyed by `(path, sorted_kwargs)` with a 1-hour TTL on every wrapped OM call.
- Repeat calls hit the cache instead of the slow shared sandbox; cached responses return in milliseconds.
- The pre-warm script in [DEMO_SCRIPT.md](DEMO_SCRIPT.md) runs every demo scenario twice before recording so cached calls dominate.

### 7. Demo mode (no sandbox needed)

- `make capture-fixtures` runs each investigation live against the sandbox and saves:
  - `demo_mode/fixtures/<id>/events.json` — every emitted `StepEvent` in order
  - `demo_mode/fixtures/<id>/timing.json` — inter-event sleep deltas in seconds
  - `demo_mode/fixtures/<id>/result.json` — the final `InvestigationResult` envelope
- `demo_runner.replay()` yields the events back out with their original timing (clamped 0.25–1.6s for snappy demos), then loads `result.json` for the final UI hydration.
- Demo mode works **even if `OM_SANDBOX_TOKEN` is invalid or unset**.

---

## OpenMetadata API surface

Every endpoint below is wrapped in [`backend/src/lighthouse/om_client.py`](backend/src/lighthouse/om_client.py); each wrapper has a comment with the exact path. All calls are validated against the live sandbox during exploration — no invented endpoints.

### Reads (11 endpoints)

| Endpoint | Powers |
|---|---|
| `GET /system/version` | Header sandbox-health indicator |
| `GET /search/query?q=&index=&size=` | Multi-index entity picker (`table_search_index`, `database_search_index`, `database_schema_search_index`) |
| `GET /tables/name/{fqn}?fields=owners,tags,columns,joins` | Full table metadata for every node we visit |
| `GET /lineage/{entityType}/name/{fqn}?upstreamDepth=3&downstreamDepth=3` | Lineage walk for why-change & blast-radius |
| `GET /tables/{id}/tableProfile?startTs=&endTs=` | Profile-history anomaly detection |
| `GET /tables/{id}/columnProfile/{column}?startTs=&endTs=` | Column-level profile history |
| `GET /dataQuality/testCases?entityLink=` | DQ test status filtered to the upstream path |
| `GET /dataQuality/testCases/testCaseResults/{fqn}?startTs=&endTs=` | DQ result history |
| `GET /databases?fields=owners,tags`, `GET /databaseSchemas?database=` | Domain discovery for onboard |
| `GET /glossaryTerms?glossary=&limit=` | Glossary section in the briefing |
| `GET /users/name/{username}` | Owner profile deep-link for notifications |
| `GET /services/ingestionPipelines?service={name}` | Discover triggerable pipelines per heal-action |

### Writes (4 endpoints, scoped + user-gated)

| Endpoint | Action surfaced in UI |
|---|---|
| `POST /services/ingestionPipelines/trigger/{id}` | Re-run an Airflow ingestion DAG |
| `PATCH /tables/{id}` (JSON Patch on `/tags/-`) | Tag a suspect entity `GovernanceStatus.In-Transition` |
| `POST /feed` (Announcement) | Post a 1-hour banner on the target |
| `POST /dataQuality/testCases/testCaseResults/{fqn}` | Queue a DQ rerun signal |

### Deep-link helpers

`om_client.OMClient.ui_url_for_table / ui_url_for_database / ui_url_for_schema / ui_url_for_user` — every fact in the UI is one click from the live OpenMetadata sandbox page.

---

## One-click remediation

After every why-change run, Lighthouse synthesizes 1–6 catalog-level remediation actions per top suspect, plus a target-level announcement. They appear in a **Suggested Actions** panel under the ranked-cause cards.

| Action kind | What it does | How it's reversible |
|---|---|---|
| `trigger-pipeline` | Re-runs a metadata ingestion DAG (real Airflow trigger) | Idempotent — re-running just refreshes metadata |
| `tag-suspect` | Applies `GovernanceStatus.In-Transition` to a suspect entity | PATCH-remove the tag |
| `announce-investigation` | Posts a 1-hour Announcement banner on the target | Auto-expires; or `DELETE /feed/{id}` |
| `mark-dq-rerun` | Posts a `Queued` test result on the failing test | Append-only history; next real run overwrites status |

**Safety constraints baked into the design:**

- Lighthouse is **read-only by default**. The OM client wrapper exposes exactly four write methods (one per action kind). No other write paths are reachable.
- Every action requires an **explicit user click**; nothing auto-executes.
- **Demo mode disables every Execute button** with an explanatory note.
- `tag-suspect` has an **allowlist**: only `GovernanceStatus.*` and `Certification.*` tags are accepted.
- Every successful execute returns the OM response (DagRun id, thread id, version bump) plus a "view in sandbox" deep-link so the user can verify the change landed.

The capability matrix was probed empirically — see [DECISIONS.md § Sandbox write-access capability matrix](DECISIONS.md) for the full list of what we tested and what's blocked.

---

## Project structure

```
lighthouse/
├── README.md                      ← this file
├── SETUP.md                       ← detailed install + token mint
├── LICENSE                        ← Apache 2.0
├── Makefile                       ← install · smoke · dev · capture-fixtures · clean
├── .env.example                   ← every required env var documented
│
├── backend/                       ← FastAPI · async Python · uv-managed
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── src/lighthouse/
│   │   ├── main.py                ← FastAPI app: 7 routes
│   │   ├── config.py              ← pydantic-settings env loader
│   │   ├── om_client.py           ← async httpx wrapper (11 reads + 4 scoped writes)
│   │   ├── cache.py               ← diskcache 1h TTL helpers
│   │   ├── models.py              ← Pydantic v2 models
│   │   ├── llm.py                 ← OpenAI async (gpt-4o JSON mode)
│   │   ├── streaming.py           ← SSE helpers
│   │   ├── demo_runner.py         ← fixture replay
│   │   └── investigations/
│   │       ├── base.py            ← shared types/utilities
│   │       ├── why_did_this_change.py
│   │       ├── blast_radius.py
│   │       ├── onboard_me.py
│   │       └── heal.py            ← suggests 4 action kinds
│   └── scripts/
│       ├── smoke_test.py          ← sandbox + OpenAI liveness
│       ├── explore_sandbox.py     ← picks demo entities by lineage richness
│       └── capture_fixtures.py    ← writes events.json + result.json per scenario
│
├── frontend/                      ← Next.js 14 App Router · TypeScript strict · Tailwind v4
│   ├── package.json
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx
│   │   │   ├── globals.css        ← dark-default theme + lineage-edge animations
│   │   │   ├── page.tsx           ← home (investigation chooser)
│   │   │   └── investigate/[id]/page.tsx
│   │   ├── components/
│   │   │   ├── LineageGraph.tsx   ← @xyflow/react custom nodes/edges
│   │   │   ├── ReasoningTrace.tsx ← live SSE rendering
│   │   │   ├── ResultPanels.tsx   ← 3 distinct result panels
│   │   │   ├── HealActions.tsx    ← Suggested Actions UI
│   │   │   ├── EntityPicker.tsx   ← debounced multi-index search
│   │   │   ├── ModeToggle.tsx     ← Live ↔ Demo
│   │   │   ├── InvestigationCard.tsx
│   │   │   └── AppHeader.tsx
│   │   └── lib/
│   │       ├── api.ts             ← fetch + EventSource wrapper
│   │       ├── types.ts           ← TS mirrors of Pydantic models
│   │       └── utils.ts
│
└── demo_mode/
    ├── scenarios.json             ← 3 captured scenarios
    ├── fixtures/
    │   ├── why_change_customer_metrics/
    │   ├── blast_radius_fact_orders/
    │   └── onboard_me_analytics/
    └── screenshots/               ← 4 real captures (home, why_change, blast_radius, onboard)
```

---

## Tech stack

| Layer | Choice | Rationale |
|---|---|---|
| Backend framework | **FastAPI** + lifespan-managed shared clients | Native SSE, native async, Pydantic-first |
| HTTP client | **`httpx.AsyncClient`** | Async, HTTP/2, drop-in for `requests` |
| Retry / backoff | **`tenacity`** | Decorator-style with exponential backoff |
| Cache | **`diskcache`** | Cross-process, durable, deterministic keys |
| Validation | **Pydantic v2** | Every I/O boundary; `SecretStr` for secrets |
| Streaming | **`sse-starlette`** | Drop-in `EventSourceResponse` |
| Logging | **`structlog`** | JSON structured logs to stdout |
| LLM | **OpenAI Python SDK (async)** | `gpt-4o` (JSON mode synthesis) + `gpt-4o-mini` (drafting) |
| Python deps | **`uv`** | Fast, reproducible, `uv.lock` |
| Frontend framework | **Next.js 14 App Router** | RSC by default, file-system routing |
| TypeScript | **strict mode** | No `any`, mirrored types from Pydantic |
| Styling | **Tailwind v4** | Utility-first, dark-default theme |
| Graph viz | **`@xyflow/react`** | Best-in-class React flow with minimap + custom node renderers |
| Markdown | **`react-markdown` + `remark-gfm`** | For the onboarding briefing |
| Icons | **`lucide-react`** | Consistent stroke style |
| Node deps | **`pnpm`** | Fast, content-addressable |

---

## How Lighthouse impacts

### Potential Impact

The three workflows Lighthouse automates are recurring weekly tasks for every data team. Each costs about an hour today and Lighthouse answers it in under thirty seconds, with citations linking back to OpenMetadata. There is no per-tenant integration cost: any OpenMetadata deployment connects with a single token.

### Creativity

The lineage graph is the **primary output**, not a side panel. Ranked cause cards bind to nodes on the graph; the blast-radius map's coloring IS the impact announcement; the onboarding briefing is footnoted directly back to entity URLs. Then every why-change result extends into a **Suggested Actions** panel that converts the diagnosis into one-click writes back to OpenMetadata — closing the loop from question to remediation in the same console.

### Technical Excellence

- Full async stack — `httpx.AsyncClient`, FastAPI background tasks, asyncio queues feeding Server-Sent Events.
- Typed contracts at every I/O boundary — Pydantic v2 on the backend, mirrored TypeScript types on the frontend.
- Real streaming reasoning trace — every step emits a `StepEvent` consumed via `EventSource`, no polling.
- Real lineage traversal — BFS for hop distance, custom path reconstruction for suspect highlighting, layered xyflow layout.
- `gpt-4o` JSON-mode synthesis (schema-bound output, not free text) plus `gpt-4o-mini` for cheap drafting.
- 3-attempt exponential-backoff retry, 1-hour disk cache keyed by `(path, sorted_kwargs)`, structured-JSON logs.

### Best Use of OpenMetadata

Lighthouse exercises a deliberately **broad** OpenMetadata surface — 11 reads + 4 scoped writes — across `table`, `database`, `databaseSchema`, `user`, `glossaryTerm`, `ingestionPipeline`, and `testCase` entity types. Reads cover lineage traversal, profiling history, data-quality test status, glossary terms, ownership, classification (tier + PII tags), semantic search, and ingestion-pipeline discovery. Writes — re-trigger ingestion DAG, apply tag, post announcement, queue DQ rerun — are surfaced through the **Suggested Actions** panel and require an explicit user click.

### User Experience

Each investigation gets a stable URL, the dev environment boots with `make dev` in ~5 s, and the lineage graph is the home for everything: clicking any node opens a detail drawer with owner, tier, tags, and a deep-link to OpenMetadata. **Demo mode** replays captured fixtures with original timing, so the full UX is reachable even when the sandbox is unreachable or a token isn't available.

---

## Honesty rules we kept

- **Read-only by default; writes are scoped + user-gated.** The OM client exposes exactly four write methods (one per heal-action kind); the UI requires an explicit click; demo mode disables execution. Everything else is GET.
- **No invented endpoints.** Every wrapper method has a comment with the exact path, validated against the live API.
- **No fake screenshots.** Every screenshot in this repo is a real capture from the running app against the live sandbox.
- **Honest about sandbox gaps.** The why-change reasoning trace says "No profile history present in sandbox — falling back to DQ status" when profile data is sparse. The narrative says so too.

---

## Known limitations

- **Profiling history is sparse to absent on the demo entities.** The why-change investigation gracefully degrades to DQ-test status + lineage structure, and the narrative says so honestly.
- **DQ test result history is empty.** Test cases exist (we found 7 on the customer_metrics upstream path, including an `Aborted` test on `dim_customers`), but `/testCaseResults` returns zero data points for them. We score off the *current* `testCaseStatus` instead of pass→fail flips.
- **No auth on the local backend.** Lighthouse is a single-user demo app; the FastAPI server trusts localhost callers. Production would require per-user OM tokens.
- **In-memory investigation registry.** Investigations are tracked in a process-local dict, which means restarting the backend loses in-flight runs.

---

## What we'd build next

- **Per-tenant OpenMetadata tokens.** Every user runs investigations as themselves; each `HealAction` write is attributable in the OM audit log.
- **Column-level lineage in the suspect path.** When the OM API returns table-level lineage but no `columnLineage` edges, the highlight is one granularity coarser than ideal. Phase 2 would walk the `columnLineage` arrays inside individual table responses and stitch them into the graph for sub-table precision.
- **Persistent investigation history + share URLs.** Every run gets a stable URL today, but it doesn't survive a backend restart. The next iteration writes runs to SQLite/Postgres so an investigation can be linked, replayed, and commented on.
- **Self-hosted LLM option.** Optional Ollama backend for teams that can't send catalog data to OpenAI.

---

## License

**Apache License 2.0** — see [LICENSE](LICENSE).

You're free to use, modify, and redistribute Lighthouse, including for commercial purposes, subject to the conditions in the LICENSE file (preservation of copyright/notice, statement of changes, patent grant). Apache 2.0 was chosen over MIT for the explicit patent grant, which matters in enterprise data-platform deployments.

---

## Acknowledgments

- The [OpenMetadata](https://open-metadata.org/) team for an excellent catalog and the public sandbox at <https://sandbox.open-metadata.org>.
- [WeMakeDevs](https://wemakedevs.org/) for organizing the hackathon and the sandbox access.
- [@xyflow/react](https://reactflow.dev/) for the graph rendering library.
- [shadcn/ui](https://ui.shadcn.com/) for the Tailwind component patterns.
- OpenAI for `gpt-4o` and `gpt-4o-mini`.

---

*Lighthouse: a visual diagnostic console for OpenMetadata. The lineage IS the answer.*
