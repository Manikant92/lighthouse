"use client";
import { useEffect, useState } from "react";
import { cn } from "@/lib/utils";
import { getHealth } from "@/lib/api";
import type { Health } from "@/lib/types";

export type Mode = "live" | "demo";

const STORAGE_KEY = "lighthouse:mode";

export function useMode(): [Mode, (m: Mode) => void] {
  const [mode, setMode] = useState<Mode>("demo");
  useEffect(() => {
    const stored = (typeof window !== "undefined" && localStorage.getItem(STORAGE_KEY)) as
      | Mode
      | null;
    if (stored === "live" || stored === "demo") setMode(stored);
  }, []);
  const update = (m: Mode) => {
    setMode(m);
    if (typeof window !== "undefined") localStorage.setItem(STORAGE_KEY, m);
  };
  return [mode, update];
}

export function ModeToggle({
  mode,
  onChange,
  className,
}: {
  mode: Mode;
  onChange: (m: Mode) => void;
  className?: string;
}) {
  const [health, setHealth] = useState<Health | null>(null);
  useEffect(() => {
    let alive = true;
    getHealth()
      .then((h) => alive && setHealth(h))
      .catch(() => alive && setHealth(null));
    return () => {
      alive = false;
    };
  }, [mode]);

  const dot =
    mode === "live"
      ? health?.om_ok
        ? "bg-normal"
        : "bg-critical"
      : "bg-accent";

  return (
    <div
      className={cn(
        "inline-flex items-center gap-3 select-none",
        className,
      )}
    >
      <div
        className={cn(
          "inline-flex items-center rounded-full border border-strong p-0.5 bg-elev",
        )}
      >
        {(["live", "demo"] as Mode[]).map((m) => (
          <button
            key={m}
            onClick={() => onChange(m)}
            className={cn(
              "px-3 py-1 text-xs font-medium rounded-full transition-colors",
              mode === m
                ? "bg-accent-soft text-accent"
                : "text-muted hover:text-foreground",
            )}
          >
            {m === "live" ? "Live" : "Demo"}
          </button>
        ))}
      </div>
      <div className="flex items-center gap-1.5 text-[11px] text-dim">
        <span className={cn("h-1.5 w-1.5 rounded-full", dot)} />
        {mode === "live"
          ? health?.om_ok
            ? `sandbox · OM ${health.om_version}`
            : "sandbox unreachable"
          : "fixture replay"}
      </div>
    </div>
  );
}
