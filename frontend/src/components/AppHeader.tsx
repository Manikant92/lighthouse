"use client";
import Link from "next/link";
import { Lightbulb } from "lucide-react";
import { ModeToggle, type Mode } from "./ModeToggle";

export function AppHeader({
  mode,
  onModeChange,
}: {
  mode: Mode;
  onModeChange: (m: Mode) => void;
}) {
  return (
    <header className="sticky top-0 z-20 backdrop-blur bg-[var(--bg)]/80 border-b border-default">
      <div className="max-w-6xl mx-auto px-6 py-3 flex items-center justify-between">
        <Link href="/" className="inline-flex items-center gap-2.5">
          <span className="h-7 w-7 rounded-md bg-accent-soft border border-[var(--accent)] flex items-center justify-center">
            <Lightbulb className="h-4 w-4 text-accent" />
          </span>
          <div className="leading-tight">
            <div className="text-sm font-semibold tracking-tight">Lighthouse</div>
            <div className="text-[10px] text-dim font-mono">
              diagnostics for your data catalog
            </div>
          </div>
        </Link>
        <ModeToggle mode={mode} onChange={onModeChange} />
      </div>
    </header>
  );
}
