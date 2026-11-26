"use client";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

export const PERIODS: { key: string; label: string }[] = [
  { key: "today", label: "Today" },
  { key: "yesterday", label: "Yesterday" },
  { key: "last_7_days", label: "Last 7 days" },
  { key: "last_30_days", label: "Last 30 days" },
  { key: "last_90_days", label: "Last 90 days" },
  { key: "this_week", label: "This week" },
  { key: "last_week", label: "Last week" },
  { key: "month_to_date", label: "Month to date" },
  { key: "last_month", label: "Last month" },
  { key: "quarter_to_date", label: "Quarter to date (FY)" },
  { key: "last_quarter", label: "Last quarter (FY)" },
  { key: "fiscal_year_to_date", label: "FY to date (Apr–Mar)" },
  { key: "last_fiscal_year", label: "Last financial year" },
  { key: "year_to_date", label: "Calendar year to date" },
  { key: "last_calendar_year", label: "Last calendar year" },
  { key: "custom", label: "Custom range" },
];

export type FilterState = {
  period: string;
  start?: string;
  end?: string;
  channels: string[];
  adPlatforms: string[];
  categories: string[];
  products: string[];
  compare: string;
};

const KEYS = ["period", "start", "end", "channels", "ad_platforms", "categories", "products", "compare"] as const;

export function useFilters() {
  const sp = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const state: FilterState = useMemo(() => ({
    period: sp.get("period") || "last_30_days",
    start: sp.get("start") || undefined,
    end: sp.get("end") || undefined,
    channels: (sp.get("channels") || "").split(",").filter(Boolean),
    adPlatforms: (sp.get("ad_platforms") || "").split(",").filter(Boolean),
    categories: (sp.get("categories") || "").split(",").filter(Boolean),
    products: (sp.get("products") || "").split(",").filter(Boolean),
    compare: sp.get("compare") || "previous_period",
  }), [sp]);

  const set = useCallback((patch: Partial<FilterState>) => {
    const next = new URLSearchParams(sp.toString());
    for (const [k, v] of Object.entries(patch)) {
      if (k === "adPlatforms") { if (Array.isArray(v) && v.length) next.set("ad_platforms", v.join(",")); else next.delete("ad_platforms"); continue; }
      if (v === undefined || v === "" || (Array.isArray(v) && v.length === 0)) next.delete(k);
      else next.set(k, Array.isArray(v) ? v.join(",") : String(v));
    }
    router.replace(`${pathname}?${next.toString()}`, { scroll: false });
  }, [sp, router, pathname]);

  /** Query string for analytics endpoints. */
  const query = useMemo(() => {
    const q = new URLSearchParams();
    q.set("period", state.period);
    if (state.period === "custom" && state.start && state.end) { q.set("start", state.start); q.set("end", state.end); }
    if (state.channels.length) q.set("channels", state.channels.join(","));
    if (state.adPlatforms.length) q.set("ad_platforms", state.adPlatforms.join(","));
    if (state.categories.length) q.set("categories", state.categories.join(","));
    if (state.products.length) q.set("products", state.products.join(","));
    return q.toString();
  }, [state]);

  /** Preserve global filters when navigating between pages. */
  const carry = useMemo(() => {
    const q = new URLSearchParams();
    for (const k of KEYS) { const v = sp.get(k); if (v) q.set(k, v); }
    const s = q.toString();
    return s ? `?${s}` : "";
  }, [sp]);

  return { ...state, set, query, carry };
}
