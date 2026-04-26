"use client";
import { useEffect, useState, use } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, AlertTriangle } from "lucide-react";
import { AppHeader } from "@/components/AppHeader";
import { ReasoningTrace } from "@/components/ReasoningTrace";
import { LineageGraphView } from "@/components/LineageGraph";
import { ResultPanel } from "@/components/ResultPanels";
import { useMode } from "@/components/ModeToggle";
import { getResult, subscribeStream } from "@/lib/api";
import type { InvestigationResult, StepEvent } from "@/lib/types";

export default function InvestigatePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const sp = useSearchParams();
  const [mode, setMode] = useMode();
  const [events, setEvents] = useState<StepEvent[]>([]);
  const [done, setDone] = useState(false);
  const [result, setResult] = useState<InvestigationResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const banner = sp.get("mode") === "demo" ? "demo" : "live";

  useEffect(() => {
    const teardown = subscribeStream(
      id,
      (ev) => setEvents((cur) => [...cur, ev]),
      async () => {
        setDone(true);
        try {
          const r = await getResult(id);
          setResult(r);
        } catch (e) {
          setError(e instanceof Error ? e.message : "result load failed");
        }
      },
      (msg) => setError(msg),
    );
    return teardown;
  }, [id]);

  // Pull intermediate result if user lands directly (e.g. from a saved URL).
  useEffect(() => {
    if (done && !result && !error) {
      getResult(id).then(setResult).catch((e) =>
        setError(e instanceof Error ? e.message : "result load failed"),
      );
    }
  }, [done, result, error, id]);

  const isOnboard = result?.investigation_type === "onboard";
  const isDemo = banner === "demo";

  return (
    <div className="flex min-h-screen flex-col">
      <AppHeader mode={mode} onModeChange={setMode} />

      <main className="flex-1 max-w-[1500px] mx-auto px-6 py-5 w-full">
        <div className="flex items-center justify-between gap-3 mb-4">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-[12px] text-muted hover:text-accent"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back
          </Link>
          {banner === "demo" && (
            <div className="inline-flex items-center gap-2 text-[11px] text-accent border border-[var(--accent)]/40 bg-accent-soft rounded-full px-3 py-1">
              <span className="h-1.5 w-1.5 rounded-full bg-accent" />
              Demo mode · replaying captured fixture
            </div>
          )}
        </div>

        {error && (
          <div className="mb-4 inline-flex items-start gap-2 text-[12px] text-critical bg-critical-soft border border-[var(--critical)]/40 rounded px-3 py-2">
            <AlertTriangle className="h-4 w-4 mt-0.5 shrink-0" />
            <div>
              <div className="font-medium">Investigation hit a snag</div>
              <div className="font-mono mt-0.5 text-[11px] break-all">{error}</div>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-[360px_1fr] gap-4 items-start">
          <div className="lg:sticky lg:top-4 lg:max-h-[calc(100vh-90px)]">
            <ReasoningTrace events={events} done={done} />
          </div>

          <div className="space-y-4 min-w-0">
            {isOnboard ? (
              result ? (
                <ResultPanel result={result} isDemo={isDemo} />
              ) : (
                <ResultSkeleton />
              )
            ) : (
              <>
                <div className="h-[520px]">
                  {result?.lineage?.nodes?.length ? (
                    <LineageGraphView graph={result.lineage} />
                  ) : (
                    <GraphSkeleton done={done} />
                  )}
                </div>
                {result ? <ResultPanel result={result} isDemo={isDemo} /> : <ResultSkeleton />}
              </>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}

function GraphSkeleton({ done }: { done: boolean }) {
  return (
    <div className="h-full rounded-xl border border-strong bg-elev flex items-center justify-center">
      <div className="text-center">
        <div className="text-[10px] uppercase tracking-[0.2em] text-dim">
          Lineage graph
        </div>
        <div className="mt-2 text-sm text-muted">
          {done ? "Render pending result load…" : "Walking lineage…"}
        </div>
      </div>
    </div>
  );
}

function ResultSkeleton() {
  return (
    <div className="h-full rounded-xl border border-strong bg-elev flex items-center justify-center">
      <div className="text-sm text-dim">Synthesizing result…</div>
    </div>
  );
}
