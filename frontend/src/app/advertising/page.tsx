"use client";
import { LineSeriesChart, RankBars } from "@/components/charts";
import { DataTable } from "@/components/data";
import { ChartCard, KpiGrid, NoDataYet, Notes, PeriodLine } from "@/components/views/common";
import { Badge } from "@/components/ui/badge";
import { Notice } from "@/components/ui/misc";
import { useApi } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { ENTITY_COLOR, SERIES } from "@/lib/utils";

export default function AdvertisingPage() {
  const f = useFilters();
  const { data, isLoading, error } = useApi<any>(`/api/analytics/advertising?${f.query}&compare=${f.compare}`);
  if (error) return <Notice tone="danger">{error.message}</Notice>;
  const s = data?.timeseries.series;
  return (
    <div className="space-y-6">
      <PeriodLine period={data?.period} />
      <Notes notes={data?.notes} />
      <KpiGrid loading={isLoading} kpis={data?.kpis} keys={["spend", "impressions", "clicks", "ctr", "cpc", "cpm", "attributed_orders", "cvr", "cpo", "attributed_revenue", "roas", "acos", "tacos", "mer"]} />
      {data && data.kpis.spend.value == null ? <NoDataYet /> : (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            <ChartCard title="Ad spend vs attributed revenue" description="INR, same axis"><LineSeriesChart data={s} unit="inr" series={[{ key: "spend", label: "Spend", color: SERIES[1] }, { key: "attributed_revenue", label: "Attributed revenue", color: SERIES[0] }]} /></ChartCard>
            <ChartCard title="ROAS and MER"><LineSeriesChart data={s} unit="ratio" series={[{ key: "roas", label: "ROAS", color: SERIES[1] }, { key: "mer", label: "MER", color: SERIES[0] }]} /></ChartCard>
            <ChartCard title="CTR and CVR (%)"><LineSeriesChart data={s} unit="pct" series={[{ key: "ctr", label: "CTR", color: SERIES[0] }, { key: "cvr", label: "CVR", color: SERIES[2] }]} /></ChartCard>
            <ChartCard title="CPC trend (INR)"><LineSeriesChart data={s} unit="inr2" series={[{ key: "cpc", label: "CPC", color: SERIES[0] }]} /></ChartCard>
            <ChartCard title="Spend by advertising platform"><RankBars data={data?.ad_platforms} labelKey="label" valueKey="spend" colorOf={(r) => ENTITY_COLOR[r.ad_platform] ?? SERIES[7]} /></ChartCard>
            <ChartCard title="Spend by destination sales channel" description="Meta/Google spend is assigned via campaign rules in Settings">
              <RankBars data={data?.channels?.filter((c: any) => c.spend != null)} labelKey="label" valueKey="spend" colorOf={(r) => ENTITY_COLOR[r.channel] ?? SERIES[7]} />
            </ChartCard>
          </div>
          <ChartCard title="Advertising platforms">
            <DataTable search={false} rows={data?.ad_platforms} columns={[
              { key: "label", label: "Platform" }, { key: "spend", label: "Spend", unit: "inr" }, { key: "impressions", label: "Impr.", unit: "num" },
              { key: "clicks", label: "Clicks", unit: "num" }, { key: "ctr", label: "CTR", unit: "pct" }, { key: "cpc", label: "CPC", unit: "inr2" },
              { key: "attributed_orders", label: "Orders", unit: "num" }, { key: "cvr", label: "CVR", unit: "pct" }, { key: "attributed_revenue", label: "Attr. revenue", unit: "inr" },
              { key: "roas", label: "ROAS", unit: "ratio" }, { key: "acos", label: "ACOS", unit: "pct" },
              { key: "attribution_windows", label: "Attribution", render: (r) => <div className="flex gap-1">{r.attribution_windows.map((w: string) => <Badge key={w} variant="outline">{w}</Badge>)}</div> },
            ]} />
          </ChartCard>
        </>
      )}
    </div>
  );
}
