"use client";
import { DataTable } from "@/components/data";
import { ChartCard, Notes, Status } from "@/components/views/common";
import { Card } from "@/components/ui/card";
import { Notice } from "@/components/ui/misc";
import { useApi } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { fmt } from "@/lib/utils";

export default function InventoryPage() {
  const f = useFilters();
  const { data, isLoading, error } = useApi<any>(`/api/analytics/inventory?${f.query}`);
  if (error) return <Notice tone="danger">{error.message}</Notice>;
  return (
    <div className="space-y-6">
      <Notes notes={data?.notes} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {data?.by_platform.map((p: any) => (
          <Card key={p.platform} className="p-4">
            <p className="text-xs text-muted-foreground">{p.label}</p>
            <p className="num text-2xl font-semibold">{fmt(p.available_qty)}</p>
            <p className="text-[11px] text-muted-foreground">{p.skus} SKUs · {p.out_of_stock} out of stock · {p.low_stock} low</p>
          </Card>
        ))}
      </div>
      {data?.settings && <p className="text-xs text-muted-foreground">Reorder qty = avg daily sales × ({data.settings.lead_time_days} lead + {data.settings.safety_stock_days} safety days) − available − in transit. Low stock = cover below {data.settings.low_cover_days} days. Change in Settings.</p>}
      <ChartCard title="Stock position and replenishment">
        <DataTable loading={isLoading} rows={data?.rows} columns={[
          { key: "name", label: "Product" }, { key: "platform_label", label: "Platform" },
          { key: "status", label: "Status", render: (r) => <Status status={r.status} /> },
          { key: "snapshot_date", label: "Snapshot" }, { key: "available_qty", label: "Available", unit: "num" },
          { key: "reserved_qty", label: "Reserved", unit: "num" }, { key: "in_transit_qty", label: "In transit", unit: "num" },
          { key: "locations", label: "Locations", unit: "num" }, { key: "avg_daily_sales", label: "Avg daily sales", unit: "num" },
          { key: "days_of_cover", label: "Days of cover", unit: "days" }, { key: "out_of_stock_days", label: "OOS days", unit: "num" },
          { key: "sell_through_pct", label: "Sell-through", unit: "pct" }, { key: "reorder_qty", label: "Reorder qty", unit: "num" },
        ]} empty="No inventory snapshots. Upload inventory reports (Amazon FBA, Instamart, …)." />
      </ChartCard>
    </div>
  );
}
