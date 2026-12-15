import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export function shortSha(sha: string): string {
  return sha.slice(0, 7);
}

export function formatNumber(n: number): string {
  return new Intl.NumberFormat("en").format(n);
}

export const CATEGORY_LABELS: Record<string, string> = {
  what_how: "What / How",
  design_decisions: "Why / Design",
  trade_offs: "Trade-offs",
  edge_cases: "Edge cases",
  extension: "Extension",
  testing_security: "Testing & security",
  ownership: "Ownership",
};
