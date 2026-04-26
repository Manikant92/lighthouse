import type {
  HealAction,
  HealResult,
  Health,
  InvestigationResult,
  InvestigationType,
  Scenario,
  SearchHit,
  StepEvent,
} from "./types";

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

async function getJson<T>(path: string): Promise<T> {
  const r = await fetch(`${BASE}${path}`, { cache: "no-store" });
  if (!r.ok) throw new Error(`${path} → ${r.status}: ${await r.text()}`);
  return r.json() as Promise<T>;
}

export async function getHealth(): Promise<Health> {
  return getJson<Health>("/api/health");
}

export async function getScenarios(): Promise<Scenario[]> {
  return getJson<Scenario[]>("/api/scenarios");
}

export async function search(q: string, size = 12): Promise<{ hits: SearchHit[] }> {
  const u = new URL(`${BASE}/api/search`);
  u.searchParams.set("q", q);
  u.searchParams.set("size", String(size));
  const r = await fetch(u.toString(), { cache: "no-store" });
  if (!r.ok) throw new Error(`/api/search → ${r.status}`);
  return r.json();
}

export async function startInvestigation(input: {
  type: InvestigationType;
  entity_fqn?: string;
  scenario_id?: string;
  mode: "live" | "demo";
}): Promise<{ investigation_id: string }> {
  const r = await fetch(`${BASE}/api/investigate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      type: input.type,
      mode: input.mode,
      entity_fqn: input.entity_fqn ?? input.scenario_id ?? "",
      scenario_id: input.scenario_id,
    }),
  });
  if (!r.ok) {
    const text = await r.text();
    throw new Error(`/api/investigate → ${r.status}: ${text}`);
  }
  return r.json();
}

export async function getResult(runId: string): Promise<InvestigationResult> {
  const r = await fetch(`${BASE}/api/investigate/${runId}/result`);
  if (!r.ok) throw new Error(`/api/investigate/${runId}/result → ${r.status}`);
  return r.json();
}

export function streamUrl(runId: string): string {
  return `${BASE}/api/investigate/${runId}/stream`;
}

export async function executeHeal(action: HealAction): Promise<HealResult> {
  const r = await fetch(`${BASE}/api/heal/execute`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(action),
  });
  if (!r.ok) {
    const text = await r.text();
    throw new Error(`/api/heal/execute → ${r.status}: ${text}`);
  }
  return r.json();
}

/** Subscribe to the SSE event stream for an investigation.
 * Returns a teardown function. */
export function subscribeStream(
  runId: string,
  onStep: (ev: StepEvent) => void,
  onComplete: (id: string) => void,
  onError?: (msg: string) => void,
): () => void {
  const es = new EventSource(streamUrl(runId));
  es.addEventListener("step", (e) => {
    try {
      const data = JSON.parse((e as MessageEvent).data) as StepEvent;
      onStep(data);
    } catch {
      // ignore malformed events
    }
  });
  es.addEventListener("complete", (e) => {
    try {
      const data = JSON.parse((e as MessageEvent).data) as { investigation_id: string };
      onComplete(data.investigation_id);
    } finally {
      es.close();
    }
  });
  es.addEventListener("error", (e) => {
    const msg = (e as MessageEvent).data || "stream error";
    if (onError) onError(String(msg));
    // EventSource auto-reconnects on transient errors; close on terminal events.
    if (es.readyState === EventSource.CLOSED) {
      es.close();
    }
  });
  return () => es.close();
}
