"use client";
import { RankBars } from "@/components/charts";
import { DataTable } from "@/components/data";
import { ChartCard, Notes } from "@/components/views/common";
import { Badge } from "@/components/ui/badge";
import { Notice } from "@/components/ui/misc";
import { useApi } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { ENTITY_COLOR, SERIES } from "@/lib/utils";

export default function PlatformsPage() {
  const f = useFilters();
  const { data, isLoading, error } = useApi<any>(`/api/analytics/platforms?${f.query}`);
  if (error) return <Notice tone="danger">{error.message}</Notice>;
  return (
    <div className="space-y-6">
      <Notes notes={data?.notes} />
      <ChartCard title="Platform comparison" description="Click a platform for its dashboard">
        <DataTable loading={isLoading} search={false} rows={data?.rows} rowHref={(r) => `/platforms/${r.key}${f.carry}`} columns={[
          { key: "label", label: "Platform" },
          { key: "type", label: "Type", render: (r) => <Badge variant={r.type === "sales_channel" ? "secondary" : "outline"}>{r.type === "sales_channel" ? "Sales channel" : "Ad platform"}</Badge> },
          { key: "revenue", label: "Revenue", unit: "inr" }, { key: "spend", label: "Ad spend", unit: "inr" }, { key: "roas", label: "ROAS", unit: "ratio" },
          { key: "mer", label: "MER", unit: "ratio" }, { key: "tacos", label: "TACOS", unit: "pct" }, { key: "ctr", label: "CTR", unit: "pct" },
          { key: "cpc", label: "CPC", unit: "inr2" }, { key: "cvr", label: "CVR", unit: "pct" }, { key: "orders", label: "Orders", unit: "num" },
          { key: "contribution_margin", label: "Contribution", unit: "inr" }, { key: "available_inventory", label: "Inventory", unit: "num" },
          { key: "growth_pct", label: "Growth", unit: "pct" },
        ]} />
      </ChartCard>
      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title="Revenue by platform"><RankBars data={data?.rows} labelKey="label" valueKey="revenue" colorOf={(r) => ENTITY_COLOR[r.key] ?? SERIES[7]} /></ChartCard>
        <ChartCard title="Ad spend by platform"><RankBars data={data?.rows} labelKey="label" valueKey="spend" colorOf={(r) => ENTITY_COLOR[r.key] ?? SERIES[7]} /></ChartCard>
      </div>
    </div>
  );
}
