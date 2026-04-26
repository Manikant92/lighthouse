"use client";
import { useEffect, useRef, useState } from "react";
import { Search, Database, Table2, Layers } from "lucide-react";
import { search } from "@/lib/api";
import type { SearchHit, InvestigationType } from "@/lib/types";
import { cn, shortFqn } from "@/lib/utils";

const KIND_ICON: Record<string, typeof Table2> = {
  table: Table2,
  database: Database,
  schema: Layers,
};

export function EntityPicker({
  investigationType,
  onPick,
}: {
  investigationType: InvestigationType;
  onPick: (hit: SearchHit) => void;
}) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const debounceRef = useRef<number | null>(null);

  useEffect(() => {
    if (debounceRef.current) window.clearTimeout(debounceRef.current);
    if (!q.trim()) {
      setHits([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    debounceRef.current = window.setTimeout(async () => {
      try {
        const res = await search(q, 12);
        const filtered = res.hits.filter((h) => {
          if (investigationType === "onboard") return h.entity_type !== "table";
          return h.entity_type === "table";
        });
        setHits(filtered);
        setErr(null);
      } catch (e) {
        setErr(e instanceof Error ? e.message : "search failed");
        setHits([]);
      } finally {
        setLoading(false);
      }
    }, 300);
    return () => {
      if (debounceRef.current) window.clearTimeout(debounceRef.current);
    };
  }, [q, investigationType]);

  const placeholder =
    investigationType === "onboard"
      ? "Search a database or schema (e.g. acme_nexus_analytics)…"
      : "Search a table (e.g. fact_orders, customer_metrics)…";

  return (
    <div className="space-y-3">
      <div className="relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-dim" />
        <input
          autoFocus
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={placeholder}
          className={cn(
            "w-full rounded-md border border-strong bg-elev py-2.5 pl-10 pr-3 text-sm",
            "placeholder:text-dim focus:outline-none focus:ring-2 focus:ring-accent/40",
          )}
        />
      </div>

      {err && <div className="text-xs text-critical">{err}</div>}

      {q && (
        <div className="rounded-md border border-default bg-elev divide-y divide-[var(--border)] max-h-72 overflow-y-auto">
          {loading && <div className="p-3 text-xs text-dim">Searching…</div>}
          {!loading && hits.length === 0 && (
            <div className="p-3 text-xs text-dim">
              No matches. Try shorter or more general terms.
            </div>
          )}
          {hits.map((h) => {
            const Icon = KIND_ICON[h.entity_type] ?? Table2;
            return (
              <button
                key={h.fqn}
                onClick={() => onPick(h)}
                className="block w-full text-left px-3 py-2.5 hover:bg-elev-2 transition-colors"
              >
                <div className="flex items-center gap-2">
                  <Icon className="h-3.5 w-3.5 text-accent" />
                  <span className="text-sm font-medium">{h.name}</span>
                  <span className="text-[10px] uppercase tracking-wider text-dim">
                    {h.entity_type}
                  </span>
                </div>
                <div
                  className="mt-0.5 text-[11px] text-muted font-mono truncate"
                  title={h.fqn}
                >
                  {shortFqn(h.fqn, 5)}
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
