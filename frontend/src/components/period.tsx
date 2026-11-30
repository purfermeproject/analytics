"use client";
import { Label, Select } from "@/components/ui/input";

export const monthLabel = (m: string) => new Date(`${m}T00:00:00`).toLocaleDateString("en-IN", { month: "short", year: "numeric" });
export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const pad = (n: number) => String(n).padStart(2, "0");
export const ymOf = (y: number, m: number) => { const d = new Date(y, m - 1, 1); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`; };
export const PRESETS = [
  { key: "this_month", label: "This month" }, { key: "last_month", label: "Last month" },
  { key: "last_3", label: "Last 3 months" }, { key: "last_6", label: "Last 6 months" }, { key: "last_12", label: "Last 12 months" },
  { key: "this_fy", label: "This financial year (Apr–Mar)" }, { key: "last_fy", label: "Last financial year" },
  { key: "this_year", label: "This calendar year" }, { key: "all", label: "All data" }, { key: "custom", label: "Choose months…" },
];
export function presetRange(key: string, dataFrom?: string): [string, string] {
  const now = new Date(); const y = now.getFullYear(), m = now.getMonth() + 1;
  const fyStart = m >= 4 ? y : y - 1;
  switch (key) {
    case "this_month": return [ymOf(y, m), ymOf(y, m)];
    case "last_month": return [ymOf(y, m - 1), ymOf(y, m - 1)];
    case "last_3": return [ymOf(y, m - 2), ymOf(y, m)];
    case "last_12": return [ymOf(y, m - 11), ymOf(y, m)];
    case "this_fy": return [ymOf(fyStart, 4), ymOf(fyStart + 1, 3)];
    case "last_fy": return [ymOf(fyStart - 1, 4), ymOf(fyStart, 3)];
    case "this_year": return [ymOf(y, 1), ymOf(y, 12)];
    case "all": return [dataFrom ? dataFrom.slice(0, 7) : ymOf(y, m - 11), ymOf(y, m)];
    default: return [ymOf(y, m - 5), ymOf(y, m)];
  }
}
export function MonthPicker({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const [y, m] = value.split("-").map(Number);
  const thisYear = new Date().getFullYear();
  const years = Array.from({ length: thisYear - 2022 + 2 }, (_, i) => 2022 + i);
  return (
    <div><Label>{label}</Label>
      <div className="flex gap-1">
        <Select aria-label={`${label} month`} value={m} onChange={(e) => onChange(ymOf(y, Number(e.target.value)))}>
          {MONTHS.map((n, i) => <option key={n} value={i + 1}>{n}</option>)}</Select>
        <Select aria-label={`${label} year`} value={y} onChange={(e) => onChange(ymOf(Number(e.target.value), m))}>
          {years.map((yy) => <option key={yy} value={yy}>{yy}</option>)}</Select>
      </div>
    </div>
  );
}

