"use client";
import { useState } from "react";
import {
  Wrench,
  Play,
  CircleCheck,
  CircleAlert,
  ExternalLink,
  Loader2,
  Tag,
  Megaphone,
  RotateCcw,
  ChevronRight,
} from "lucide-react";
import { executeHeal } from "@/lib/api";
import type { HealAction, HealResult } from "@/lib/types";
import { cn } from "@/lib/utils";

const KIND_META: Record<
  HealAction["kind"],
  { icon: typeof Play; tone: string; label: string }
> = {
  "trigger-pipeline": {
    icon: Play,
    tone: "text-accent",
    label: "Re-run ingestion",
  },
  "tag-suspect": { icon: Tag, tone: "text-important", label: "Apply tag" },
  "announce-investigation": {
    icon: Megaphone,
    tone: "text-info",
    label: "Announce",
  },
  "mark-dq-rerun": {
    icon: RotateCcw,
    tone: "text-normal",
    label: "Rerun DQ test",
  },
};

interface RowState {
  status: "idle" | "running" | "ok" | "error";
  result?: HealResult;
  error?: string;
}

export function HealActions({
  actions,
  disabled,
}: {
  actions: HealAction[];
  disabled?: boolean;
}) {
  const [states, setStates] = useState<Record<string, RowState>>({});
  if (!actions || actions.length === 0) return null;

  const exec = async (a: HealAction) => {
    setStates((s) => ({ ...s, [a.id]: { status: "running" } }));
    try {
      const r = await executeHeal(a);
      setStates((s) => ({
        ...s,
        [a.id]: { status: r.ok ? "ok" : "error", result: r, error: r.ok ? undefined : r.message },
      }));
    } catch (e) {
      setStates((s) => ({
        ...s,
        [a.id]: { status: "error", error: e instanceof Error ? e.message : "failed" },
      }));
    }
  };

  return (
    <div className="rounded-lg border border-strong bg-elev-2">
      <div className="flex items-center justify-between gap-3 px-4 py-2 border-b border-default">
        <div className="flex items-center gap-2">
          <Wrench className="h-3.5 w-3.5 text-accent" />
          <div className="text-[10px] uppercase tracking-[0.2em] text-dim">
            Suggested actions
          </div>
        </div>
        <div className="text-[10px] text-dim flex items-center gap-1.5">
          <span
            className="h-1.5 w-1.5 rounded-full"
            style={{ background: "var(--important)" }}
          />
          writes to OpenMetadata
        </div>
      </div>
      <div className="p-3 space-y-2">
        {disabled && (
          <div className="text-[11px] text-dim mb-1">
            Demo mode is read-only — actions are listed but disabled. Switch to
            <span className="text-accent"> Live </span>
            to execute.
          </div>
        )}
        {actions.map((a) => {
          const meta = KIND_META[a.kind];
          const Icon = meta.icon;
          const st = states[a.id]?.status ?? "idle";
          return (
            <div
              key={a.id}
              className={cn(
                "rounded-md border bg-elev px-3 py-2.5 transition-colors",
                st === "ok"
                  ? "border-[var(--normal)]"
                  : st === "error"
                    ? "border-[var(--critical)]"
                    : "border-default",
              )}
            >
              <div className="flex items-start gap-3">
                <div
                  className={cn(
                    "h-7 w-7 shrink-0 rounded-full flex items-center justify-center",
                    "bg-[var(--bg-elev-2)] border border-default",
                  )}
                >
                  <Icon className={cn("h-3.5 w-3.5", meta.tone)} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-[12.5px] font-medium leading-snug">{a.title}</div>
                  <div className="mt-0.5 text-[11.5px] text-muted leading-snug">
                    {a.description}
                  </div>
                  <div className="mt-1 text-[10px] text-dim flex items-center gap-2">
                    <span className="rounded bg-[var(--bg-elev-2)] border border-default px-1 py-0.5 font-mono uppercase tracking-wider">
                      {meta.label}
                    </span>
                    <span className="font-mono truncate" title={a.target_label}>
                      {a.target_label}
                    </span>
                  </div>
                  {st === "ok" && states[a.id]?.result && (
                    <ResultRow r={states[a.id]!.result!} />
                  )}
                  {st === "error" && (
                    <div className="mt-2 text-[11px] text-critical flex items-start gap-1.5">
                      <CircleAlert className="h-3 w-3 mt-0.5 shrink-0" />
                      <span>{states[a.id]?.error ?? "Failed"}</span>
                    </div>
                  )}
                </div>
                <button
                  disabled={disabled || st === "running" || st === "ok"}
                  onClick={() => exec(a)}
                  className={cn(
                    "shrink-0 inline-flex items-center gap-1.5 text-[11px] rounded px-2.5 py-1.5 border",
                    st === "ok"
                      ? "border-[var(--normal)] text-normal bg-normal-soft cursor-default"
                      : st === "running"
                        ? "border-strong text-muted cursor-wait"
                        : "border-strong text-foreground hover:bg-elev-2",
                    (disabled || st === "running" || st === "ok") && "opacity-90",
                  )}
                >
                  {st === "running" ? (
                    <>
                      <Loader2 className="h-3 w-3 animate-spin" /> Executing
                    </>
                  ) : st === "ok" ? (
                    <>
                      <CircleCheck className="h-3 w-3" /> Done
                    </>
                  ) : (
                    <>
                      <Play className="h-3 w-3" />
                      Execute
                    </>
                  )}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function ResultRow({ r }: { r: HealResult }) {
  return (
    <div className="mt-2 text-[11px] text-normal flex items-start gap-1.5">
      <CircleCheck className="h-3 w-3 mt-0.5 shrink-0" />
      <div className="min-w-0 flex-1">
        <div>{r.message}</div>
        {r.evidence && Object.keys(r.evidence).length > 0 && (
          <details className="mt-0.5 text-dim">
            <summary className="cursor-pointer hover:text-muted">
              <ChevronRight className="inline h-3 w-3" /> evidence
            </summary>
            <pre className="mt-1 font-mono text-[10.5px] overflow-x-auto">
              {JSON.stringify(r.evidence, null, 2)}
            </pre>
          </details>
        )}
        {r.sandbox_url && (
          <a
            href={r.sandbox_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 mt-0.5 text-accent hover:underline"
          >
            <ExternalLink className="h-3 w-3" /> view in sandbox
          </a>
        )}
      </div>
    </div>
  );
}
