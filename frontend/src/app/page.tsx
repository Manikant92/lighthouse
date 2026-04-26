"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Github, ExternalLink, BookOpen, Search, GitBranch, Loader2 } from "lucide-react";
import { AppHeader } from "@/components/AppHeader";
import { InvestigationCard } from "@/components/InvestigationCard";
import { EntityPicker } from "@/components/EntityPicker";
import { useMode } from "@/components/ModeToggle";
import { getScenarios, startInvestigation } from "@/lib/api";
import type { InvestigationType, Scenario, SearchHit } from "@/lib/types";
import { cn } from "@/lib/utils";

const ICONS = {
  "why-change": Search,
  "blast-radius": GitBranch,
  onboard: BookOpen,
} as const;

export default function Home() {
  const [mode, setMode] = useMode();
  const [investigation, setInvestigation] = useState<InvestigationType>("why-change");
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();

  useEffect(() => {
    let alive = true;
    getScenarios()
      .then((s) => alive && setScenarios(s))
      .catch(() => alive && setScenarios([]));
    return () => {
      alive = false;
    };
  }, []);

  const filteredScenarios = scenarios.filter((s) => s.type === investigation);

  const startWithEntity = async (hit: SearchHit) => {
    setBusy(true);
    setError(null);
    try {
      const r = await startInvestigation({
        type: investigation,
        entity_fqn: hit.fqn,
        mode: "live",
      });
      router.push(`/investigate/${r.investigation_id}?type=${investigation}&mode=live`);
    } catch (e) {
      setBusy(false);
      setError(e instanceof Error ? e.message : "failed to start");
    }
  };

  const startWithScenario = async (sc: Scenario) => {
    setBusy(true);
    setError(null);
    try {
      const r = await startInvestigation({
        type: sc.type,
        scenario_id: sc.id,
        mode: "demo",
      });
      router.push(`/investigate/${r.investigation_id}?type=${sc.type}&mode=demo`);
    } catch (e) {
      setBusy(false);
      setError(e instanceof Error ? e.message : "failed to start");
    }
  };

  return (
    <div className="flex min-h-screen flex-col">
      <AppHeader mode={mode} onModeChange={setMode} />

      <main className="flex-1 max-w-6xl mx-auto px-6 pt-12 pb-16 w-full">
        <section className="mb-10">
          <h1 className="text-3xl md:text-4xl font-semibold tracking-tight">
            Three questions every data team asks weekly.
            <br />
            <span className="text-accent">Answered with lineage, not chat.</span>
          </h1>
          <p className="mt-4 text-muted max-w-2xl text-[15px] leading-relaxed">
            Lighthouse is a visual diagnostic console for OpenMetadata. The
            lineage graph IS the answer — highlighted, ranked, and footnoted
            with clickable sandbox URLs. Diagnose and remediate from the same
            console.
          </p>
        </section>

        <section>
          <div className="text-[10px] uppercase tracking-[0.2em] text-dim mb-3">
            Pick an investigation
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {(["why-change", "blast-radius", "onboard"] as InvestigationType[]).map((t) => (
              <InvestigationCard
                key={t}
                type={t}
                selected={investigation === t}
                onClick={() => setInvestigation(t)}
              />
            ))}
          </div>
        </section>

        <section className="mt-10">
          <div className="rounded-xl border border-strong bg-elev p-5">
            <div className="flex items-center justify-between">
              <div>
                <div className="text-[10px] uppercase tracking-[0.2em] text-dim">
                  {mode === "live" ? "Pick an entity" : "Pick a captured demo scenario"}
                </div>
                <div className="text-sm text-muted mt-0.5">
                  {(() => {
                    const Icon = ICONS[investigation];
                    return (
                      <span className="inline-flex items-center gap-1.5">
                        <Icon className="h-3.5 w-3.5 text-accent" />
                        {investigation === "why-change"
                          ? "We'll walk lineage upstream and rank suspect hops."
                          : investigation === "blast-radius"
                            ? "We'll walk lineage downstream and group impact by owner."
                            : "We'll discover and rank tables in this domain."}
                      </span>
                    );
                  })()}
                </div>
              </div>
              {busy && <Loader2 className="h-4 w-4 animate-spin text-accent" />}
            </div>

            <div className="mt-4">
              {mode === "live" ? (
                <EntityPicker
                  investigationType={investigation}
                  onPick={startWithEntity}
                />
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {filteredScenarios.length === 0 && (
                    <div className="col-span-full text-sm text-dim">
                      No demo scenarios captured for this investigation type.
                      Run <code className="font-mono">make capture-fixtures</code> to populate.
                    </div>
                  )}
                  {filteredScenarios.map((s) => (
                    <button
                      key={s.id}
                      disabled={busy}
                      onClick={() => startWithScenario(s)}
                      className={cn(
                        "text-left rounded-lg border border-strong bg-elev-2 hover:bg-elev px-4 py-3.5",
                        "transition-colors",
                        busy && "opacity-50 cursor-wait",
                      )}
                    >
                      <div className="text-[10px] uppercase tracking-wider text-dim">
                        {s.type}
                      </div>
                      <div className="mt-1 text-sm font-medium">{s.title}</div>
                      <div className="mt-1 text-[12px] text-muted leading-snug">
                        {s.caption}
                      </div>
                      <div className="mt-2 text-[11px] text-dim font-mono truncate">
                        {s.entity_fqn}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {error && (
              <div className="mt-3 text-[12px] text-critical bg-critical-soft border border-[var(--critical)]/40 rounded px-3 py-2">
                {error}
              </div>
            )}
          </div>
        </section>
      </main>

      <footer className="border-t border-default text-[11px] text-dim">
        <div className="max-w-6xl mx-auto px-6 py-5 flex items-center justify-between flex-wrap gap-2">
          <span className="font-mono">Built for the WeMakeDevs × OpenMetadata Hackathon · 2026</span>
          <div className="flex items-center gap-4">
            <a
              href="https://sandbox.open-metadata.org"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 hover:text-accent"
            >
              OM Sandbox <ExternalLink className="h-3 w-3" />
            </a>
            <a
              href="https://github.com/"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 hover:text-accent"
            >
              <Github className="h-3 w-3" /> Repo
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
