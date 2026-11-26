"use client";
import { BarSeriesChart, LineSeriesChart, RankBars } from "@/components/charts";
import { DataTable } from "@/components/data";
import { ChartCard, KpiGrid, NoDataYet, Notes, PeriodLine } from "@/components/views/common";
import { Notice, Tabs } from "@/components/ui/misc";
import { useApi } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { ENTITY_COLOR, SERIES } from "@/lib/utils";
import { useState } from "react";

const GRAINS = [{ key: "auto", label: "Auto" }, { key: "day", label: "Daily" }, { key: "week", label: "Weekly" }, { key: "month", label: "Monthly" }, { key: "quarter", label: "Quarterly" }, { key: "year", label: "Yearly" }] as const;

export default function SalesPage() {
  const f = useFilters();
  const [grain, setGrain] = useState<string>("auto");
  const { data, isLoading, error } = useApi<any>(`/api/analytics/sales?${f.query}&compare=${f.compare}${grain !== "auto" ? `&grain=${grain}` : ""}`);
  if (error) return <Notice tone="danger">{error.message}</Notice>;
  const empty = data && data.kpis.revenue.value == null;
  return (
    <div className="space-y-6">
      <PeriodLine period={data?.period} />
      <KpiGrid loading={isLoading} kpis={data?.kpis} keys={["revenue", "gross_revenue", "net_revenue", "orders", "units_sold", "aov", "asp", "return_rate", "cancellation_rate", "sessions", "session_conversion_rate"]} />
      {empty ? <NoDataYet /> : (
        <>
          <div className="flex justify-end"><Tabs value={grain} onChange={setGrain} items={GRAINS as any} /></div>
          <Notes notes={data?.timeseries.notes} />
          <div className="grid gap-4 lg:grid-cols-2">
            <ChartCard title="Revenue trend"><BarSeriesChart data={data?.timeseries.series} unit="inr" series={[{ key: "revenue", label: "Revenue", color: SERIES[0] }]} /></ChartCard>
            <ChartCard title="Orders and units"><LineSeriesChart data={data?.timeseries.series} series={[{ key: "orders", label: "Orders", color: SERIES[0] }, { key: "units_sold", label: "Units", color: SERIES[1] }]} /></ChartCard>
            <ChartCard title="Revenue by sales channel"><RankBars data={data?.channels} labelKey="label" valueKey="revenue" colorOf={(r) => ENTITY_COLOR[r.channel] ?? SERIES[7]} /></ChartCard>
            <ChartCard title="Channel contribution">
              <DataTable search={false} rows={data?.channels?.filter((c: any) => c.revenue != null)} columns={[
                { key: "label", label: "Channel" }, { key: "revenue", label: "Revenue", unit: "inr" }, { key: "share_pct", label: "Share", unit: "pct" },
                { key: "orders", label: "Orders", unit: "num" }, { key: "units_sold", label: "Units", unit: "num" }, { key: "tacos", label: "TACOS", unit: "pct" },
              ]} />
            </ChartCard>
          </div>
          <ChartCard title="Top cities" description="Only reports with city-level detail">
            <DataTable rows={data?.geography} columns={[
              { key: "city", label: "City" }, { key: "platform", label: "Channel" }, { key: "revenue", label: "Revenue", unit: "inr" },
              { key: "orders", label: "Orders", unit: "num" }, { key: "units_sold", label: "Units", unit: "num" },
            ]} empty="No city-level sales data in this period." />
          </ChartCard>
        </>
      )}
    </div>
  );
}
