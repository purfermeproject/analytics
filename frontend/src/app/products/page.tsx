"use client";
import { RankBars } from "@/components/charts";
import { DataTable } from "@/components/data";
import { ChartCard, Notes } from "@/components/views/common";
import { Badge } from "@/components/ui/badge";
import { Notice } from "@/components/ui/misc";
import { useApi } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { SERIES, fmt } from "@/lib/utils";

export default function ProductsPage() {
  const f = useFilters();
  const { data, isLoading, error } = useApi<any>(`/api/analytics/products?${f.query}`);
  if (error) return <Notice tone="danger">{error.message}</Notice>;
  const rows = data?.products ?? [];
  return (
    <div className="space-y-6">
      <Notes notes={data?.notes} />
      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title="Revenue by product"><RankBars data={rows.slice(0, 10)} labelKey="name" valueKey="revenue" /></ChartCard>
        <ChartCard title="Units sold by product"><RankBars data={rows.slice(0, 10)} labelKey="name" valueKey="units_sold" unit="num" colorOf={() => SERIES[2]} /></ChartCard>
      </div>
      <ChartCard title="Unified product performance" description="Marketplace identifiers are mapped to internal products via the Product Master">
        <DataTable loading={isLoading} rows={rows} initialSort={{ key: "revenue", dir: "desc" }} columns={[
          { key: "name", label: "Product", render: (r) => <span className="flex items-center gap-2">{r.name}{!r.mapped && <Badge variant="warning">unmapped</Badge>}{r.is_bundle && <Badge variant="outline">bundle</Badge>}</span> },
          { key: "category", label: "Category" },
          { key: "revenue", label: "Revenue", unit: "inr" }, { key: "units_sold", label: "Units", unit: "num" },
          { key: "by_platform", label: "By platform", value: (r) => Object.keys(r.by_platform ?? {}).join(", "),
            render: (r) => <span className="text-muted-foreground">{Object.entries(r.by_platform ?? {}).map(([k, v]: any) => `${k} ${fmt(v.revenue, "inr")}`).join(" · ")}</span> },
          { key: "ad_spend", label: "Ad spend (direct)", unit: "inr" }, { key: "roas", label: "ROAS", unit: "ratio" },
          { key: "gross_profit", label: "Gross profit", unit: "inr" }, { key: "return_rate", label: "Return rate", unit: "pct" },
          { key: "sales_velocity", label: "Units/day", unit: "num" }, { key: "available_inventory", label: "Stock", unit: "num" },
          { key: "growth_pct", label: "Growth", unit: "pct" },
        ]} rowKey={(r) => r.key} />
      </ChartCard>
    </div>
  );
}
