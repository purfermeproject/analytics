"use client";
import { ArrowDown, ArrowUp, ArrowUpDown, Search } from "lucide-react";
import Link from "next/link";
import * as React from "react";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/misc";
import { cn, fmt, type Unit } from "@/lib/utils";

export type Kpi = { value: number | null; previous: number | null; change_pct: number | null };

export function KpiCard({ label, kpi, unit = "num", lowerIsBetter, hint, loading }: {
  label: string; kpi?: Kpi; unit?: Unit; lowerIsBetter?: boolean; hint?: string; loading?: boolean;
}) {
  const ch = kpi?.change_pct;
  const good = ch == null ? null : lowerIsBetter ? ch < 0 : ch > 0;
  return (
    <Card className="p-4" title={hint}>
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      {loading ? <Skeleton className="mt-2 h-7 w-24" /> : (
        <p className={cn("num mt-1 text-2xl font-semibold tracking-tight", kpi?.value == null && "text-muted-foreground")}>{fmt(kpi?.value, unit)}</p>
      )}
      <div className="mt-1 flex items-center gap-1 text-[11px] text-muted-foreground">
        {ch != null ? (
          <span className={cn("inline-flex items-center gap-0.5 font-medium", good ? "text-[var(--status-good)]" : "text-[var(--status-bad)]")}>
            {ch >= 0 ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />}
            {Math.abs(ch).toFixed(1)}%
          </span>
        ) : <span>No comparison</span>}
        {kpi?.previous != null && <span>vs {fmt(kpi.previous, unit)}</span>}
      </div>
    </Card>
  );
}

export type Column<T> = {
  key: string;
  label: string;
  unit?: Unit;
  align?: "left" | "right";
  render?: (row: T) => React.ReactNode;
  value?: (row: T) => number | string | null | undefined;
  className?: string;
};

export function DataTable<T extends Record<string, any>>({ rows, columns, loading, search = true, rowHref, empty = "No data for the selected filters.", maxHeight = 520, initialSort, rowKey }: {
  rows: T[] | undefined; columns: Column<T>[]; loading?: boolean; search?: boolean; rowHref?: (r: T) => string; empty?: string;
  maxHeight?: number; initialSort?: { key: string; dir: "asc" | "desc" }; rowKey?: (r: T, i: number) => string;
}) {
  const [q, setQ] = React.useState("");
  const [sort, setSort] = React.useState(initialSort);
  const val = (c: Column<T>, r: T) => (c.value ? c.value(r) : r[c.key]);
  const data = React.useMemo(() => {
    let out = rows ?? [];
    if (q) {
      const s = q.toLowerCase();
      out = out.filter((r) => columns.some((c) => String(val(c, r) ?? "").toLowerCase().includes(s)));
    }
    if (sort) {
      const c = columns.find((x) => x.key === sort.key);
      if (c) out = [...out].sort((a, b) => {
        const va = val(c, a), vb = val(c, b);
        if (va == null && vb == null) return 0;
        if (va == null) return 1;
        if (vb == null) return -1;
        const r = typeof va === "number" && typeof vb === "number" ? va - vb : String(va).localeCompare(String(vb));
        return sort.dir === "asc" ? r : -r;
      });
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, q, sort, columns]);

  return (
    <div className="space-y-2">
      {search && (
        <div className="relative max-w-xs">
          <Search className="absolute left-2.5 top-2.5 size-3.5 text-muted-foreground" />
          <Input placeholder="Search…" value={q} onChange={(e) => setQ(e.target.value)} className="h-8 pl-8 text-xs" aria-label="Search table" />
        </div>
      )}
      <div className="overflow-auto rounded-md border" style={{ maxHeight }}>
        <table className="w-full border-collapse text-xs">
          <thead className="sticky top-0 z-10 bg-muted">
            <tr>
              {columns.map((c) => {
                const right = c.align === "right" || (c.unit && c.align !== "left");
                const active = sort?.key === c.key;
                return (
                  <th key={c.key} className={cn("whitespace-nowrap px-3 py-2 font-medium text-muted-foreground", right ? "text-right" : "text-left")}>
                    <button className={cn("inline-flex items-center gap-1 hover:text-foreground", active && "text-foreground")}
                      onClick={() => setSort({ key: c.key, dir: active && sort?.dir === "desc" ? "asc" : "desc" })}>
                      {c.label}
                      {active ? (sort?.dir === "asc" ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />) : <ArrowUpDown className="size-3 opacity-40" />}
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {loading && !rows ? Array.from({ length: 5 }).map((_, i) => (
              <tr key={i}><td colSpan={columns.length} className="px-3 py-2"><Skeleton className="h-4 w-full" /></td></tr>
            )) : data.length === 0 ? (
              <tr><td colSpan={columns.length} className="px-3 py-8 text-center text-muted-foreground">{empty}</td></tr>
            ) : data.map((r, i) => (
              <tr key={rowKey ? rowKey(r, i) : i} className="border-t hover:bg-accent/40">
                {columns.map((c, ci) => {
                  const right = c.align === "right" || (c.unit && c.align !== "left");
                  const content = c.render ? c.render(r) : c.unit ? fmt(val(c, r) as number, c.unit) : (val(c, r) ?? "—");
                  return (
                    <td key={c.key} className={cn("whitespace-nowrap px-3 py-2", right && "num text-right", c.className)}>
                      {ci === 0 && rowHref ? <Link href={rowHref(r)} className="font-medium hover:underline">{content}</Link> : content}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows && rows.length > 0 && <p className="text-[11px] text-muted-foreground">{data.length} of {rows.length} rows · “—” means data unavailable</p>}
    </div>
  );
}
