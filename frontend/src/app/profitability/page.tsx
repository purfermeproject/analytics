"use client";
import { useState } from "react";
import { DataTable } from "@/components/data";
import { ChartCard, Notes } from "@/components/views/common";
import { KpiCard } from "@/components/data";
import { Badge } from "@/components/ui/badge";
import { Notice, Tabs } from "@/components/ui/misc";
import { useApi } from "@/lib/api";
import { useFilters } from "@/lib/filters";

const k = (v: number | null | undefined) => ({ value: v ?? null, previous: null, change_pct: null });

export default function ProfitabilityPage() {
  const f = useFilters();
  const [by, setBy] = useState<"channel" | "product">("channel");
  const { data, isLoading, error } = useApi<any>(`/api/analytics/profitability?${f.query}&by=${by}`);
  if (error) return <Notice tone="danger">{error.message}</Notice>;
  const t = data?.totals;
  return (
    <div className="space-y-6">
      {data?.provisional && !data?.no_sales && <Notice tone="warning"><p><b>Provisional.</b> Some cost or settlement data is missing — see the Status column. Missing costs are not estimated unless configured in Settings.</p></Notice>}
      <Notes notes={data?.notes} />
      {t && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          <KpiCard label="Revenue (as reported)" unit="inr" kpi={k(t.revenue)} />
          <KpiCard label="Net realised revenue" unit="inr" kpi={k(t.net_realised_revenue)} />
          <KpiCard label="COGS" unit="inr" kpi={k(t.cogs)} />
          <KpiCard label="Gross profit" unit="inr" kpi={k(t.gross_profit)} />
          <KpiCard label="Gross margin" unit="pct" kpi={k(t.gross_margin_pct)} />
          <KpiCard label="Contribution margin" unit="inr" kpi={k(t.contribution_margin)} />
          <KpiCard label="Ad spend" unit="inr" kpi={k(t.ad_spend)} />
          <KpiCard label="ROAS (attributed)" unit="ratio" kpi={k(t.roas)} />
          <KpiCard label="MER" unit="ratio" kpi={k(t.mer)} />
          <KpiCard label="Break-even ROAS" unit="ratio" kpi={k(t.break_even_roas)} />
        </div>
      )}
      <ChartCard title="Advertising cost by platform" description="Ad spend is a cost in the P&L. ROAS uses platform-attributed revenue; Meta/Google spend reaches a sales channel’s P&L only through campaign → channel rules (Settings).">
        <DataTable search={false} rows={data?.ad_costs} empty="No advertising reports in this period." columns={[
          { key: "label", label: "Ad platform" }, { key: "spend", label: "Spend", unit: "inr" },
          { key: "attributed_revenue", label: "Attributed revenue", unit: "inr" }, { key: "roas", label: "ROAS", unit: "ratio" },
          { key: "acos", label: "ACOS", unit: "pct" }, { key: "attributed_orders", label: "Orders", unit: "num" }, { key: "cpo", label: "Cost / order", unit: "inr2" },
          { key: "destination_spend", label: "Spend by sales channel", value: (r) => Object.keys(r.destination_spend ?? {}).join(" "),
            render: (r) => <span className="text-muted-foreground">{Object.entries(r.destination_spend ?? {}).map(([c, v]: any) => `${c === "unassigned" ? "Unassigned" : c}: ₹${Math.round(v ?? 0).toLocaleString("en-IN")}`).join(" · ")}</span> },
        ]} />
      </ChartCard>
      <Tabs value={by} onChange={setBy} items={[{ key: "channel", label: "By channel" }, { key: "product", label: "By product" }]} />
      <ChartCard title={by === "channel" ? "Channel P&L" : "Product P&L"} description="Revenue → ex-GST → realised → gross profit → contribution margin">
        <DataTable loading={isLoading} rows={data?.rows} columns={[
          { key: "label", label: by === "channel" ? "Channel" : "Product" },
          { key: "revenue", label: "Revenue", unit: "inr" }, { key: "revenue_ex_gst", label: "Ex-GST", unit: "inr" },
          { key: "net_realised_revenue", label: "Realised", unit: "inr" }, { key: "cogs", label: "COGS", unit: "inr" },
          { key: "gross_profit", label: "Gross profit", unit: "inr" }, { key: "gross_margin_pct", label: "GM %", unit: "pct" },
          { key: "marketplace_commission", label: "Commission", unit: "inr" }, { key: "fulfilment_charges", label: "Fulfilment", unit: "inr" },
          { key: "shipping_charges", label: "Shipping", unit: "inr" }, { key: "other_deductions", label: "Other", unit: "inr" },
          { key: "ad_spend", label: "Ad spend", unit: "inr" }, { key: "roas", label: "ROAS", unit: "ratio" }, { key: "contribution_margin", label: "Contribution", unit: "inr" },
          { key: "contribution_margin_pct", label: "CM %", unit: "pct" }, { key: "break_even_roas", label: "BE ROAS", unit: "ratio" },
          { key: "settlement_amount", label: "Settlement", unit: "inr" },
          { key: "provisional", label: "Status", value: (r) => (r.provisional ? 1 : 0),
            render: (r) => r.provisional ? <Badge variant="warning" title={r.provisional_reasons.join("\n")}>Provisional</Badge> : <Badge variant="success">Final</Badge> },
          { key: "provisional_reasons", label: "Missing data", value: (r) => r.provisional_reasons.join("; "), className: "whitespace-normal min-w-64 text-muted-foreground" },
        ]} />
      </ChartCard>
    </div>
  );
}
