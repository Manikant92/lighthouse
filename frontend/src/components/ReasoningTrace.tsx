"use client";
import { useEffect, useRef } from "react";
import {
  Loader2,
  CircleCheck,
  CircleAlert,
  TriangleAlert,
  ChevronRight,
} from "lucide-react";
import type { StepEvent } from "@/lib/types";
import { cn, formatTime } from "@/lib/utils";

const ICON: Record<StepEvent["status"], typeof Loader2> = {
  start: Loader2,
  progress: Loader2,
  ok: CircleCheck,
  warn: TriangleAlert,
  error: CircleAlert,
};

const COLOR: Record<StepEvent["status"], string> = {
  start: "text-accent",
  progress: "text-accent",
  ok: "text-normal",
  warn: "text-important",
  error: "text-critical",
};

export function ReasoningTrace({
  events,
  done,
}: {
  events: StepEvent[];
  done: boolean;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [events.length, done]);

  // A step_id is "resolved" once a terminal event (ok/warn/error) has arrived.
  // Start/progress rows for resolved step_ids render as quiet, past-tense
  // context — no spinner — so the trace stops looking unfinished after a run.
  const resolved = new Set<string>();
  for (const ev of events) {
    if (ev.status === "ok" || ev.status === "warn" || ev.status === "error") {
      resolved.add(ev.step_id);
    }
  }

  return (
    <div className="rounded-xl border border-strong bg-elev overflow-hidden flex flex-col h-full max-h-[calc(100vh-110px)]">
      <div className="flex items-center justify-between px-4 py-3 border-b border-default bg-elev-2">
        <div>
          <div className="text-[10px] tracking-[0.18em] uppercase text-dim">
            Reasoning trace
          </div>
          <div className="text-sm text-muted">
            {done
              ? `Completed (${events.length} step${events.length === 1 ? "" : "s"})`
              : "Running…"}
          </div>
        </div>
        {!done && <Loader2 className="h-4 w-4 animate-spin text-accent" />}
      </div>
      <div ref={scrollRef} className="flex-1 overflow-y-auto p-3 space-y-1">
        {events.length === 0 && (
          <div className="text-sm text-dim p-3">Waiting for first event…</div>
        )}
        {events.map((ev, i) => {
          const isInFlight = ev.status === "start" || ev.status === "progress";
          const isSettled = isInFlight && resolved.has(ev.step_id);
          const Icon = isSettled ? ChevronRight : ICON[ev.status];
          const colorClass = isSettled ? "text-dim" : COLOR[ev.status];
          const titleClass = isSettled ? "text-muted" : "text-foreground";
          const animate = isInFlight && !isSettled;
          return (
            <div
              key={`${ev.step_id}-${i}`}
              className="grid grid-cols-[16px_1fr_auto] gap-3 items-start py-1.5 px-2 rounded hover:bg-elev-2"
            >
              <Icon
                className={cn(
                  "h-4 w-4 mt-0.5 shrink-0",
                  colorClass,
                  animate && "animate-spin",
                )}
              />
              <div className="min-w-0">
                <div className={cn("text-[13px] leading-snug", titleClass)}>
                  {ev.title}
                </div>
                {ev.detail && (
                  <div className="text-[11px] text-dim mt-0.5">{ev.detail}</div>
                )}
                {ev.payload && Object.keys(ev.payload).length > 0 && (
                  <details className="mt-0.5 text-[11px] text-dim">
                    <summary className="cursor-pointer hover:text-muted">
                      <ChevronRight className="inline h-3 w-3" /> payload
                    </summary>
                    <pre className="mt-1 font-mono text-[10.5px] overflow-x-auto">
                      {JSON.stringify(ev.payload, null, 2)}
                    </pre>
                  </details>
                )}
              </div>
              <div className="text-[10px] text-dim shrink-0 font-mono">
                {formatTime(ev.timestamp)}
              </div>
            </div>
          );
        })}
        {done && (
          <div className="text-[11px] text-dim mt-2 px-2 flex items-center gap-1.5">
            <CircleCheck className="h-3 w-3 text-normal" />
            stream complete
          </div>
        )}
      </div>
    </div>
  );
}
