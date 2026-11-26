import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

const inr0 = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
const inr2 = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 });
const num0 = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const num2 = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });

export type Unit = "inr" | "inr2" | "num" | "pct" | "ratio" | "days";

/** Format a metric. null/undefined = unavailable (shown as an em dash), never 0. */
export function fmt(v: number | null | undefined, unit: Unit = "num"): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  switch (unit) {
    case "inr":
      return Math.abs(v) >= 1e7 ? `₹${num2.format(v / 1e7)} Cr` : Math.abs(v) >= 1e5 ? `₹${num2.format(v / 1e5)} L` : inr0.format(v);
    case "inr2":
      return inr2.format(v);
    case "pct":
      return `${num2.format(v)}%`;
    case "ratio":
      return `${num2.format(v)}×`;
    case "days":
      return `${num0.format(v)} d`;
    default:
      return Math.abs(v) >= 1e5 ? num0.format(v) : num2.format(v);
  }
}

export function fmtCompact(v: number | null | undefined): string {
  if (v === null || v === undefined) return "";
  if (Math.abs(v) >= 1e7) return `${(v / 1e7).toFixed(1)}Cr`;
  if (Math.abs(v) >= 1e5) return `${(v / 1e5).toFixed(1)}L`;
  if (Math.abs(v) >= 1e3) return `${(v / 1e3).toFixed(0)}k`;
  return `${Math.round(v)}`;
}

export function fmtDate(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v.length === 10 ? `${v}T00:00:00` : v);
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export function fmtDateTime(v: string | null | undefined): string {
  if (!v) return "—";
  return new Date(v).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

export const SERIES = Array.from({ length: 8 }, (_, i) => `var(--series-${i + 1})`);

/** Fixed colour per entity so filters never repaint survivors. */
export const ENTITY_COLOR: Record<string, string> = {
  amazon: SERIES[0], amazon_ads: SERIES[0],
  shopify: SERIES[1],
  flipkart: SERIES[2], flipkart_ads: SERIES[2],
  instamart: SERIES[3], instamart_ads: SERIES[3],
  meta_ads: SERIES[6],
  google_ads: SERIES[5],
  unassigned: "var(--chart-axis)",
};
