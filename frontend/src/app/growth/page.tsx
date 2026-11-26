"use client";
import { useState } from "react";
import { BarSeriesChart, LineSeriesChart } from "@/components/charts";
import { DataTable } from "@/components/data";
import { ChartCard, Notes } from "@/components/views/common";
import { Badge } from "@/components/ui/badge";
import { Notice, Tabs } from "@/components/ui/misc";
import { useApi } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { SERIES, cn, fmt, fmtDate } from "@/lib/utils";

const M = [["revenue", "Revenue", "inr"], ["orders", "Orders", "num"], ["spend", "Ad spend", "inr"], ["mer", "MER", "ratio"], ["aov", "AOV", "inr2"]] as const;

export default function GrowthPage() {
  const f = useFilters();
  const [grain, setGrain] = useState("month");
  const [cal, setCal] = useState("fiscal");
  const { data, isLoading, error } = useApi<any>(`/api/analytics/growth?${f.query}&grain=${grain}&calendar=${cal}`);
  if (error) return <Notice tone="danger">{error.message}</Notice>;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-2">
        <Tabs value={grain} onChange={setGrain} items={[{ key: "day", label: "Daily" }, { key: "week", label: "Weekly" }, { key: "month", label: "Monthly" }, { key: "quarter", label: "Quarterly" }, { key: "year", label: "Yearly" }]} />
        <Tabs value={cal} onChange={setCal} items={[{ key: "fiscal", label: "Financial year (Apr–Mar)" }, { key: "calendar", label: "Calendar year" }]} />
      </div>
      <ChartCard title="Period comparisons" description="As of the end of the selected range. Only periods with source data are compared.">
        <div className="overflow-auto">
          <table className="w-full text-xs">
            <thead><tr className="text-left text-muted-foreground"><th className="py-2 pr-3">Comparison</th>{M.map(([k, l]) => <th key={k} className="px-3 text-right">{l}</th>)}</tr></thead>
            <tbody>
              {data?.comparisons.map((c: any) => (
                <tr key={c.key} className="border-t">
                  <td className="py-2 pr-3"><p className="font-medium">{c.label}</p><p className="text-muted-foreground">{fmtDate(c.current_period[0])}–{fmtDate(c.current_period[1])} vs {fmtDate(c.previous_period[0])}–{fmtDate(c.previous_period[1])}</p></td>
                  {M.map(([k, , u]) => {
                    const m = c.metrics[k];
                    return <td key={k} className="num px-3 text-right">{fmt(m.value, u as any)}<br />
                      {m.change_pct == null ? <span className="text-muted-foreground">—</span> :
                        <span className={cn(m.change_pct >= 0 ? "text-[var(--status-good)]" : "text-[var(--status-bad)]")}>{m.change_pct >= 0 ? "+" : ""}{m.change_pct.toFixed(1)}%</span>}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ChartCard>
      <Notes notes={data?.notes} />
      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title="Revenue vs same period last year"><BarSeriesChart data={data?.series} unit="inr" series={[{ key: "revenue", label: "This period", color: SERIES[0] }, { key: "revenue_last_year", label: "Last year", color: SERIES[1] }]} /></ChartCard>
        <ChartCard title="Revenue growth % (period on period)"><LineSeriesChart data={data?.series} unit="pct" series={[{ key: "revenue_pop_pct", label: "Revenue growth", color: SERIES[0] }]} /></ChartCard>
      </div>
      <ChartCard title="Growth table">
        <DataTable loading={isLoading} search={false} rows={data?.series} columns={[
          { key: "label", label: "Period" }, { key: "revenue", label: "Revenue", unit: "inr" },
          { key: "revenue_pop_pct", label: "vs prev.", unit: "pct" }, { key: "revenue_last_year", label: "Last year", unit: "inr" },
          { key: "revenue_yoy_pct", label: "YoY", unit: "pct" }, { key: "orders", label: "Orders", unit: "num" },
          { key: "spend", label: "Ad spend", unit: "inr" }, { key: "spend_pop_pct", label: "Spend vs prev.", unit: "pct" }, { key: "mer", label: "MER", unit: "ratio" },
        ]} />
      </ChartCard>
      <p className="text-xs text-muted-foreground"><Badge variant="outline">Tip</Badge> Use “FY to date” or “Last financial year” in the period selector for Indian financial-year reporting.</p>
    </div>
  );
}
