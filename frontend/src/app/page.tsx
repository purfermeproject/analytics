"use client";
import Link from "next/link";
import { BarSeriesChart, LineSeriesChart, RankBars } from "@/components/charts";
import { DataTable } from "@/components/data";
import { ChartCard, Freshness, KpiGrid, NoDataYet, Notes, PeriodLine, Status } from "@/components/views/common";
import { Notice } from "@/components/ui/misc";
import { useApi } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { ENTITY_COLOR, SERIES, fmt } from "@/lib/utils";

export default function OverviewPage() {
  const f = useFilters();
  const { data, isLoading, error } = useApi<any>(`/api/analytics/overview?${f.query}&compare=${f.compare}`);
  if (error) return <Notice tone="danger">{error.message}</Notice>;
  const k = data?.kpis;
  const empty = data && k.revenue.value == null && k.spend.value == null;
  const series = data?.timeseries.series;
  return (
    <div className="space-y-6">
      <PeriodLine period={data?.period} />
      <Notes notes={[...(data?.notes ?? []), ...(data?.timeseries.notes ?? [])]} />
      <KpiGrid loading={isLoading} kpis={k} keys={["revenue", "net_revenue", "spend", "orders", "units_sold", "aov", "mer", "roas", "tacos", "ctr", "cpc", "cvr", "gross_profit", "contribution_margin"]} />
      {empty ? <NoDataYet /> : (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            <ChartCard title="Revenue vs advertising spend" description="Actual sales revenue and total ad spend (INR, same axis)">
              <LineSeriesChart data={series} unit="inr" series={[{ key: "revenue", label: "Revenue", color: SERIES[0] }, { key: "spend", label: "Ad spend", color: SERIES[1] }]} />
            </ChartCard>
            <ChartCard title="Advertising efficiency" description="MER uses actual revenue; ROAS uses platform-attributed revenue">
              <LineSeriesChart data={series} unit="ratio" series={[{ key: "mer", label: "MER", color: SERIES[0] }, { key: "roas", label: "ROAS", color: SERIES[1] }]} />
            </ChartCard>
            <ChartCard title="Sales over time" description={`Revenue per ${data?.timeseries.grain ?? "period"}`}>
              <BarSeriesChart data={series} unit="inr" series={[{ key: "revenue", label: "Revenue", color: SERIES[0] }]} />
            </ChartCard>
            <ChartCard title="Platform revenue contribution" description="Share of actual sales revenue by sales channel">
              <RankBars data={data?.channels} labelKey="label" valueKey="revenue" colorOf={(r) => ENTITY_COLOR[r.channel] ?? SERIES[7]} />
            </ChartCard>
            <ChartCard title="Advertising spend by platform">
              <RankBars data={data?.ad_platforms} labelKey="label" valueKey="spend" colorOf={(r) => ENTITY_COLOR[r.ad_platform] ?? SERIES[7]} />
            </ChartCard>
            <ChartCard title="Product revenue" description="Top products by revenue">
              <RankBars data={data?.top_products?.slice(0, 8)} labelKey="name" valueKey="revenue" />
            </ChartCard>
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            <ChartCard title="Best-selling products" className="lg:col-span-2">
              <DataTable search={false} rows={data?.top_products} maxHeight={320} columns={[
                { key: "name", label: "Product" }, { key: "revenue", label: "Revenue", unit: "inr" }, { key: "units_sold", label: "Units", unit: "num" },
                { key: "gross_profit", label: "Gross profit", unit: "inr" }, { key: "growth_pct", label: "Growth", unit: "pct" },
              ]} />
            </ChartCard>
            <ChartCard title="Data freshness" description="Latest report date per source">
              <Freshness items={data?.freshness} />
            </ChartCard>
            <ChartCard title="Underperforming products" description="Largest revenue decline vs comparison period">
              <DataTable search={false} rows={data?.underperforming_products} maxHeight={260} empty="No product declines to show." columns={[
                { key: "name", label: "Product" }, { key: "revenue", label: "Revenue", unit: "inr" }, { key: "growth_pct", label: "Change", unit: "pct" },
              ]} />
            </ChartCard>
            <ChartCard title="Product profitability" description="Gross profit (requires COGS in Product Master)">
              <RankBars data={data?.product_profitability?.slice(0, 6)} labelKey="name" valueKey="gross_profit" colorOf={() => SERIES[2]} />
            </ChartCard>
            <ChartCard title="Inventory availability" actions={<Link href={`/inventory${f.carry}`} className="text-xs text-primary underline">Details</Link>}>
              <div className="space-y-2 text-xs">
                {data?.inventory.by_platform.length ? data.inventory.by_platform.map((p: any) => (
                  <div key={p.platform} className="flex justify-between"><span>{p.label}</span>
                    <span className="num">{fmt(p.available_qty)} units · {p.out_of_stock} OOS · {p.low_stock} low</span></div>
                )) : <p className="text-muted-foreground">No inventory snapshots.</p>}
                {data?.inventory.alerts.slice(0, 5).map((a: any, i: number) => (
                  <div key={i} className="flex items-center justify-between border-t pt-2"><span className="truncate pr-2">{a.name} · {a.platform_label}</span><Status status={a.status} /></div>
                ))}
              </div>
            </ChartCard>
          </div>
        </>
      )}
    </div>
  );
}
