import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function shortFqn(fqn: string, max = 4): string {
  const parts = fqn.split(".");
  if (parts.length <= max) return fqn;
  return [...parts.slice(0, 1), "…", ...parts.slice(-2)].join(".");
}

export function leafName(fqn: string): string {
  const parts = fqn.split(".");
  return parts[parts.length - 1];
}

export function formatTime(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  } catch {
    return iso;
  }
}

export function initialsFor(s: string): string {
  if (!s) return "?";
  const parts = s.replace(/[._-]/g, " ").split(/\s+/).filter(Boolean);
  return (parts[0]?.[0] ?? "?").toUpperCase() + (parts[1]?.[0]?.toUpperCase() ?? "");
}
