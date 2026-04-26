"use client";
import { Search, GitBranch, BookOpen } from "lucide-react";
import type { InvestigationType } from "@/lib/types";
import { cn } from "@/lib/utils";

const META = {
  "why-change": {
    icon: Search,
    title: "Why did this change?",
    desc: "Walk lineage upstream from a column or table; pinpoint the suspect hop with profiling and DQ history.",
    accent: "var(--critical)",
  },
  "blast-radius": {
    icon: GitBranch,
    title: "What breaks if I change this?",
    desc: "Walk lineage downstream; produce a blast-radius graph and copy-to-Slack owner notifications.",
    accent: "var(--important)",
  },
  onboard: {
    icon: BookOpen,
    title: "Onboard me to this domain",
    desc: "Pick a database or schema; produce a 2-page briefing with footnoted citations to the live sandbox.",
    accent: "var(--accent)",
  },
} as const;

export function InvestigationCard({
  type,
  selected,
  onClick,
}: {
  type: InvestigationType;
  selected?: boolean;
  onClick?: () => void;
}) {
  const m = META[type];
  const Icon = m.icon;
  return (
    <button
      onClick={onClick}
      className={cn(
        "group text-left bg-elev rounded-xl border p-5 transition-all",
        "hover:bg-elev-2 hover:-translate-y-0.5 hover:shadow-lg hover:shadow-black/40",
        selected
          ? "border-[var(--accent)] ring-1 ring-[var(--accent)]/40"
          : "border-strong",
      )}
    >
      <div
        className="inline-flex items-center justify-center h-9 w-9 rounded-lg mb-4"
        style={{
          background: "rgba(255,255,255,0.04)",
          color: m.accent,
          border: `1px solid ${m.accent}`,
        }}
      >
        <Icon className="h-4 w-4" />
      </div>
      <div className="text-base font-semibold leading-snug">{m.title}</div>
      <div className="mt-2 text-[13px] text-muted leading-relaxed">{m.desc}</div>
      <div className="mt-4 text-[11px] text-dim flex items-center gap-1.5">
        <span className="font-mono">{type}</span>
        <span>→</span>
        <span className="text-accent">explore</span>
      </div>
    </button>
  );
}
