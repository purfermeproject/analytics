"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { LineSeriesChart, RankBars } from "@/components/charts";
import { DataTable } from "@/components/data";
import { ChartCard, KpiGrid, NoDataYet, Notes, PeriodLine } from "@/components/views/common";
import { Notice } from "@/components/ui/misc";
import { useApi } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { ENTITY_COLOR, SERIES } from "@/lib/utils";

const ORDER = ["revenue", "net_revenue", "orders", "units_sold", "aov", "spend", "ctr", "cpc", "cvr", "attributed_revenue", "roas", "acos", "tacos", "mer", "gross_profit", "contribution_margin"];

export default function PlatformDetail() {
  const { key } = useParams<{ key: string }>();
  const f = useFilters();
  const { data, isLoading, error } = useApi<any>(`/api/analytics/platforms/${key}?${f.query}`);
  if (error) return <Notice tone="danger">{error.message}</Notice>;
  const isAds = data && !data.platform.sales_channel;
  const empty = data && (data.kpis.revenue?.value ?? null) == null && data.kpis.spend.value == null;
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="font-serif text-2xl font-semibold">{data?.platform.label ?? "…"}</h2>
        <Link href={`/platforms${f.carry}`} className="text-xs text-primary underline">All platforms</Link>
      </div>
      <PeriodLine period={data?.period} />
      <Notes notes={data?.notes} />
      <KpiGrid loading={isLoading} kpis={data?.kpis} keys={ORDER} />
      {empty ? <NoDataYet /> : (
        <div className="grid gap-4 lg:grid-cols-2">
          {!isAds && <ChartCard title="Revenue vs ad spend"><LineSeriesChart data={data?.timeseries.series} unit="inr" series={[{ key: "revenue", label: "Revenue", color: SERIES[0] }, { key: "spend", label: "Ad spend", color: SERIES[1] }]} /></ChartCard>}
          {isAds && <ChartCard title="Spend vs attributed revenue"><LineSeriesChart data={data?.timeseries.series} unit="inr" series={[{ key: "spend", label: "Spend", color: SERIES[1] }, { key: "attributed_revenue", label: "Attributed revenue", color: SERIES[0] }]} /></ChartCard>}
          <ChartCard title="ROAS trend"><LineSeriesChart data={data?.timeseries.series} unit="ratio" series={[{ key: "roas", label: "ROAS", color: SERIES[1] }]} /></ChartCard>
          {isAds && <ChartCard title="Spend by destination channel" description="Configured campaign → channel rules"><RankBars data={data?.channels} labelKey="label" valueKey="spend" colorOf={(r) => ENTITY_COLOR[r.channel] ?? SERIES[7]} /></ChartCard>}
          {!isAds && <ChartCard title="Top products"><RankBars data={data?.top_products?.slice(0, 8)} labelKey="name" valueKey="revenue" /></ChartCard>}
          <ChartCard title="Top campaigns" className="lg:col-span-2">
            <DataTable search={false} rows={data?.campaigns} columns={[
              { key: "campaign_name", label: "Campaign" }, { key: "spend", label: "Spend", unit: "inr" }, { key: "clicks", label: "Clicks", unit: "num" },
              { key: "ctr", label: "CTR", unit: "pct" }, { key: "cpc", label: "CPC", unit: "inr2" }, { key: "attributed_revenue", label: "Attr. revenue", unit: "inr" },
              { key: "roas", label: "ROAS", unit: "ratio" }, { key: "acos", label: "ACOS", unit: "pct" },
            ]} empty="No campaign data." />
          </ChartCard>
        </div>
      )}
    </div>
  );
}
