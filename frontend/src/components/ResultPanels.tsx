"use client";
import { useState } from "react";
import {
  Copy,
  ExternalLink,
  ShieldAlert,
  AlertTriangle,
  CheckCircle2,
  Crown,
  Database,
  Mail,
  Hash,
  TrendingUp,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { InvestigationResult } from "@/lib/types";
import { cn, leafName } from "@/lib/utils";
import { HealActions } from "./HealActions";

const CRIT_ICON = {
  critical: ShieldAlert,
  important: AlertTriangle,
  normal: CheckCircle2,
} as const;

const CRIT_BG = {
  critical: "bg-critical-soft text-critical",
  important: "bg-important-soft text-important",
  normal: "bg-normal-soft text-normal",
} as const;

const CONFIDENCE_BADGE = {
  high: "bg-normal-soft text-normal",
  medium: "bg-important-soft text-important",
  low: "bg-critical-soft text-critical",
} as const;

function ConfidenceBadge({ c }: { c: InvestigationResult["confidence"] }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 text-[10px] uppercase tracking-wider rounded px-1.5 py-0.5 font-medium",
        CONFIDENCE_BADGE[c],
      )}
    >
      Confidence · {c}
    </span>
  );
}

function HeaderBar({ result }: { result: InvestigationResult }) {
  return (
    <div className="px-5 pt-5 pb-3 border-b border-default">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-[10px] uppercase tracking-[0.2em] text-dim flex items-center gap-2">
            <span>{result.investigation_type}</span>
            <span>·</span>
            <ConfidenceBadge c={result.confidence} />
          </div>
          <div className="mt-1.5 text-base font-semibold leading-snug">{result.summary}</div>
          <div className="mt-1 text-[11px] text-muted font-mono truncate" title={result.target_fqn}>
            {result.target_fqn}
          </div>
        </div>
        {result.sandbox_url && (
          <a
            href={result.sandbox_url}
            target="_blank"
            rel="noreferrer"
            className="shrink-0 inline-flex items-center gap-1.5 rounded border border-strong bg-elev-2 hover:bg-elev px-2.5 py-1 text-[12px] text-accent"
          >
            <ExternalLink className="h-3 w-3" />
            Open in Sandbox
          </a>
        )}
      </div>
    </div>
  );
}

function CauseCardsSection({ result }: { result: InvestigationResult }) {
  if (result.cause_cards.length === 0) {
    return (
      <div className="text-sm text-dim">No anomalies ranked.</div>
    );
  }
  return (
    <div className="space-y-2">
      <h3 className="text-[10px] uppercase tracking-[0.2em] text-dim mb-1">Ranked causes</h3>
      {result.cause_cards.map((c) => (
        <div
          key={c.rank}
          className={cn(
            "rounded-lg border p-3.5",
            c.rank === 1
              ? "border-[var(--critical)] bg-critical-soft"
              : "border-strong bg-elev-2",
          )}
        >
          <div className="flex items-start gap-3">
            <div
              className={cn(
                "h-7 w-7 rounded-full flex items-center justify-center text-[12px] font-semibold shrink-0",
                c.rank === 1 ? "bg-critical text-white" : "bg-elev text-muted",
              )}
            >
              #{c.rank}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 flex-wrap">
                <div className="font-medium text-sm">{c.name}</div>
                <span className="text-[10px] text-dim font-mono">hop = {c.hop_distance}</span>
                <span className="text-[10px] text-dim font-mono">score = {c.score}</span>
              </div>
              <div className="mt-1 text-[11px] text-muted font-mono break-all">{c.fqn}</div>
              <div className="mt-2 text-[12px] text-foreground">{c.evidence}</div>
              {c.explanation && (
                <div className="mt-2 text-[12px] text-muted leading-relaxed">{c.explanation}</div>
              )}
              {c.sandbox_url && (
                <a
                  href={c.sandbox_url}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-2 inline-flex items-center gap-1 text-[11px] text-accent hover:underline"
                >
                  <ExternalLink className="h-3 w-3" /> Open in Sandbox
                </a>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

function NarrativeSection({ markdown }: { markdown: string }) {
  return (
    <div className="rounded-lg border border-strong bg-elev-2 p-4 lh-prose text-sm">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{markdown}</ReactMarkdown>
    </div>
  );
}

function ImpactList({ result }: { result: InvestigationResult }) {
  return (
    <div className="space-y-2">
      <h3 className="text-[10px] uppercase tracking-[0.2em] text-dim mb-1">
        Impacted entities ({result.impact_items.length})
      </h3>
      {result.impact_items.map((i) => {
        const Icon = CRIT_ICON[i.criticality];
        return (
          <div
            key={i.fqn}
            className="rounded-md border border-strong bg-elev-2 px-3.5 py-2.5 flex items-center gap-3"
          >
            <span
              className={cn(
                "h-7 w-7 rounded-full flex items-center justify-center shrink-0",
                CRIT_BG[i.criticality],
              )}
            >
              <Icon className="h-3.5 w-3.5" />
            </span>
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-medium truncate">{i.name}</div>
              <div className="text-[10.5px] text-muted font-mono truncate" title={i.fqn}>
                {i.fqn}
              </div>
            </div>
            <div className="text-[10px] text-dim shrink-0 flex items-center gap-2">
              {i.tier && (
                <span className="inline-flex items-center gap-1 text-accent">
                  <Crown className="h-3 w-3" />
                  {i.tier}
                </span>
              )}
              {i.owner && <span>· {i.owner}</span>}
            </div>
            {i.sandbox_url && (
              <a href={i.sandbox_url} target="_blank" rel="noreferrer" className="text-dim hover:text-accent">
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}
          </div>
        );
      })}
    </div>
  );
}

function NotificationsSection({ result }: { result: InvestigationResult }) {
  if (result.notifications.length === 0) return null;
  return (
    <div className="space-y-2">
      <h3 className="text-[10px] uppercase tracking-[0.2em] text-dim mb-1">Owners to notify</h3>
      {result.notifications.map((n) => {
        const Icon = CRIT_ICON[n.criticality];
        return (
          <div
            key={n.owner}
            className="rounded-md border border-strong bg-elev-2 px-3.5 py-3 flex items-center gap-3"
          >
            <span
              className={cn(
                "h-8 w-8 rounded-full flex items-center justify-center shrink-0",
                CRIT_BG[n.criticality],
              )}
            >
              <Icon className="h-4 w-4" />
            </span>
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-medium">@{n.owner}</div>
              <div className="text-[11px] text-muted">
                Owns {n.impacted_entities.length} impacted entit
                {n.impacted_entities.length === 1 ? "y" : "ies"} ·{" "}
                <span className="capitalize">{n.criticality}</span>
              </div>
            </div>
            {n.sandbox_url && (
              <a
                href={n.sandbox_url}
                target="_blank"
                rel="noreferrer"
                className="text-[11px] text-accent hover:underline shrink-0"
              >
                <Mail className="inline h-3 w-3 mr-1" /> profile
              </a>
            )}
          </div>
        );
      })}
    </div>
  );
}

function CitationsSection({ result }: { result: InvestigationResult }) {
  if (result.citations.length === 0) return null;
  return (
    <div className="rounded-lg border border-default bg-elev p-3 text-[11px]">
      <div className="text-[10px] uppercase tracking-[0.2em] text-dim mb-1.5">
        Citations · sandbox links
      </div>
      <ol className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-1">
        {result.citations.map((c) => (
          <li key={c.n} className="flex items-start gap-1.5 truncate">
            <span className="text-dim font-mono">[{c.n}]</span>
            <a
              href={c.url}
              target="_blank"
              rel="noreferrer"
              className="text-accent hover:underline truncate"
              title={c.label}
            >
              {leafName(c.label.replace(/^.*?:\s*/, ""))}
            </a>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function WhyChangePanel({
  result,
  isDemo,
}: {
  result: InvestigationResult;
  isDemo?: boolean;
}) {
  return (
    <div className="rounded-xl border border-strong bg-elev overflow-hidden">
      <HeaderBar result={result} />
      <div className="p-5 space-y-5">
        <CauseCardsSection result={result} />
        {result.heal_actions && result.heal_actions.length > 0 && (
          <HealActions actions={result.heal_actions} disabled={isDemo} />
        )}
        <NarrativeSection markdown={result.narrative} />
        <CitationsSection result={result} />
      </div>
    </div>
  );
}

export function BlastRadiusPanel({ result }: { result: InvestigationResult }) {
  const [copied, setCopied] = useState(false);
  const onCopy = async () => {
    try {
      await navigator.clipboard.writeText(result.narrative);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // ignore
    }
  };
  return (
    <div className="rounded-xl border border-strong bg-elev overflow-hidden">
      <HeaderBar result={result} />
      <div className="p-5 space-y-5">
        <NotificationsSection result={result} />
        <ImpactList result={result} />
        <div className="rounded-lg border border-strong bg-elev-2">
          <div className="flex items-center justify-between px-4 py-2 border-b border-default">
            <div className="text-[10px] uppercase tracking-[0.2em] text-dim">
              Slack-ready announcement
            </div>
            <button
              onClick={onCopy}
              className={cn(
                "inline-flex items-center gap-1 text-[11px] rounded px-2 py-1 border",
                copied
                  ? "border-[var(--normal)] text-normal bg-normal-soft"
                  : "border-strong text-muted hover:text-foreground",
              )}
            >
              <Copy className="h-3 w-3" />
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
          <div className="lh-prose text-sm p-4">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{result.narrative}</ReactMarkdown>
          </div>
        </div>
        <CitationsSection result={result} />
      </div>
    </div>
  );
}

export function OnboardPanel({ result }: { result: InvestigationResult }) {
  return (
    <div className="rounded-xl border border-strong bg-elev overflow-hidden">
      <HeaderBar result={result} />
      <div className="grid grid-cols-1 lg:grid-cols-[220px_1fr] gap-0">
        <aside className="border-r border-default bg-elev-2 p-4 hidden lg:block">
          <div className="text-[10px] uppercase tracking-[0.2em] text-dim mb-2">
            Top tables
          </div>
          <div className="space-y-1.5">
            {result.briefing_tables.slice(0, 10).map((t) => (
              <a
                key={t.fqn}
                href={t.sandbox_url ?? "#"}
                target="_blank"
                rel="noreferrer"
                className="block rounded px-2 py-1.5 hover:bg-elev text-[12px]"
              >
                <div className="flex items-center gap-2">
                  <span className="text-dim font-mono w-5">#{t.rank}</span>
                  <span className="truncate">{t.name}</span>
                </div>
                <div className="ml-7 text-[10px] text-dim flex items-center gap-2">
                  {t.tier && <span className="text-accent">{t.tier}</span>}
                  {t.owner && <span>· {t.owner}</span>}
                </div>
              </a>
            ))}
          </div>
        </aside>
        <div className="p-5 lh-prose">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{result.narrative}</ReactMarkdown>
        </div>
      </div>
    </div>
  );
}

export function ResultPanel({
  result,
  isDemo,
}: {
  result: InvestigationResult;
  isDemo?: boolean;
}) {
  if (result.investigation_type === "why-change")
    return <WhyChangePanel result={result} isDemo={isDemo} />;
  if (result.investigation_type === "blast-radius") return <BlastRadiusPanel result={result} />;
  return <OnboardPanel result={result} />;
}
