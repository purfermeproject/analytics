"use client";
import { Database } from "lucide-react";
import Link from "next/link";
import { KpiCard, type Kpi } from "@/components/data";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, Notice } from "@/components/ui/misc";
import { fmtDate, fmtDateTime, type Unit } from "@/lib/utils";

export type KpiDef = { key: string; label: string; unit: Unit; lowerIsBetter?: boolean; hint?: string };

export const KPI_DEFS: Record<string, KpiDef> = {
  revenue: { key: "revenue", label: "Revenue", unit: "inr", hint: "Actual sales revenue from sales reports (basis set in Settings)" },
  gross_revenue: { key: "gross_revenue", label: "Gross revenue", unit: "inr" },
  net_revenue: { key: "net_revenue", label: "Net revenue", unit: "inr", hint: "After discounts and refunds, where reported" },
  spend: { key: "spend", label: "Ad spend", unit: "inr", lowerIsBetter: true },
  orders: { key: "orders", label: "Orders", unit: "num" },
  units_sold: { key: "units_sold", label: "Units sold", unit: "num" },
  roas: { key: "roas", label: "ROAS (attributed)", unit: "ratio", hint: "Platform-attributed revenue ÷ ad spend. Not de-duplicated across platforms." },
  mer: { key: "mer", label: "MER", unit: "ratio", hint: "Total sales revenue ÷ total ad spend" },
  tacos: { key: "tacos", label: "TACOS", unit: "pct", lowerIsBetter: true, hint: "Ad spend ÷ total revenue × 100" },
  ctr: { key: "ctr", label: "CTR", unit: "pct" },
  cpc: { key: "cpc", label: "CPC", unit: "inr2", lowerIsBetter: true },
  cpm: { key: "cpm", label: "CPM", unit: "inr2", lowerIsBetter: true },
  cvr: { key: "cvr", label: "CVR", unit: "pct", hint: "Attributed orders ÷ clicks × 100" },
  cpo: { key: "cpo", label: "Cost per order", unit: "inr2", lowerIsBetter: true },
  acos: { key: "acos", label: "ACOS", unit: "pct", lowerIsBetter: true },
  aov: { key: "aov", label: "Avg order value", unit: "inr2" },
  asp: { key: "asp", label: "Avg selling price", unit: "inr2" },
  impressions: { key: "impressions", label: "Impressions", unit: "num" },
  clicks: { key: "clicks", label: "Clicks", unit: "num" },
  attributed_revenue: { key: "attributed_revenue", label: "Attributed revenue", unit: "inr" },
  attributed_orders: { key: "attributed_orders", label: "Attributed orders", unit: "num" },
  new_to_brand_orders: { key: "new_to_brand_orders", label: "New-to-brand orders", unit: "num" },
  return_rate: { key: "return_rate", label: "Return rate", unit: "pct", lowerIsBetter: true },
  cancellation_rate: { key: "cancellation_rate", label: "Cancellation rate", unit: "pct", lowerIsBetter: true },
  sessions: { key: "sessions", label: "Sessions", unit: "num" },
  session_conversion_rate: { key: "session_conversion_rate", label: "Session conversion", unit: "pct" },
  gross_profit: { key: "gross_profit", label: "Gross profit", unit: "inr", hint: "Provisional when COGS or GST data is missing" },
  contribution_margin: { key: "contribution_margin", label: "Contribution margin", unit: "inr", hint: "After COGS, fees and ad spend" },
};

export function KpiGrid({ kpis, keys, loading }: { kpis?: Record<string, Kpi>; keys: string[]; loading?: boolean }) {
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
      {keys.filter((k) => !kpis || k in kpis).map((k) => {
        const d = KPI_DEFS[k];
        return <KpiCard key={k} label={d.label} unit={d.unit} lowerIsBetter={d.lowerIsBetter} hint={d.hint} kpi={kpis?.[k]} loading={loading} />;
      })}
    </div>
  );
}

export function Notes({ notes }: { notes?: string[] }) {
  if (!notes?.length) return null;
  return <Notice tone="info">{notes.map((n, i) => <p key={i}>{n}</p>)}</Notice>;
}

export function ChartCard({ title, description, children, className, actions }: { title: string; description?: string; children: React.ReactNode; className?: string; actions?: React.ReactNode }) {
  return (
    <Card className={className}>
      <CardHeader className="flex-row items-start justify-between space-y-0">
        <div>
          <CardTitle>{title}</CardTitle>
          {description && <p className="mt-1 text-xs text-muted-foreground">{description}</p>}
        </div>
        {actions}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

export function PeriodLine({ period }: { period?: { start: string; end: string; compare_start?: string; compare_end?: string } }) {
  if (!period) return null;
  return (
    <p className="text-xs text-muted-foreground">
      {fmtDate(period.start)} – {fmtDate(period.end)}
      {period.compare_start && <> · compared with {fmtDate(period.compare_start)} – {fmtDate(period.compare_end)}</>}
      {" · "}INR · Asia/Kolkata
    </p>
  );
}

export function NoDataYet() {
  return (
    <EmptyState icon={<Database className="size-6" />} title="No data in this period"
      action={<Link href="/upload" className="text-sm font-medium text-primary underline">Upload reports</Link>}>
      Upload platform reports, or choose a period that has data (see Data freshness).
    </EmptyState>
  );
}

export function Freshness({ items }: { items?: any[] }) {
  if (!items?.length) return <p className="text-xs text-muted-foreground">No data imported yet.</p>;
  const today = new Date();
  return (
    <div className="divide-y">
      {items.map((f) => {
        const latest = f.latest_data_date ? new Date(`${f.latest_data_date}T00:00:00`) : null;
        const age = latest ? Math.floor((today.getTime() - latest.getTime()) / 86400000) : null;
        return (
          <div key={f.source_platform} className="flex items-center justify-between py-2 text-xs">
            <div>
              <p className="font-medium">{f.label}</p>
              <p className="text-muted-foreground">{Object.keys(f.datasets).join(", ")} · imported {fmtDateTime(f.last_import_at)}</p>
            </div>
            <div className="text-right">
              <p className="num">{fmtDate(f.latest_data_date)}</p>
              {age != null && <Badge variant={age <= 3 ? "success" : age <= 10 ? "warning" : "danger"}>{age === 0 ? "today" : `${age} d old`}</Badge>}
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function Status({ status }: { status: string }) {
  const map: Record<string, ["success" | "warning" | "danger" | "muted" | "secondary", string]> = {
    ready: ["secondary", "Ready to import"], committed: ["success", "Imported"], partial: ["warning", "Partially imported"],
    failed: ["danger", "Failed"], rejected: ["muted", "Rejected"], rolled_back: ["muted", "Rolled back"],
    needs_mapping: ["warning", "Needs mapping"], needs_period: ["warning", "Needs period"], needs_review: ["warning", "Needs review"],
    duplicate_file: ["muted", "Duplicate file"], unreadable: ["danger", "Unreadable"], empty: ["muted", "Empty"], pending: ["muted", "Pending"],
    out_of_stock: ["danger", "Out of stock"], low: ["warning", "Low stock"], ok: ["success", "OK"], no_sales_data: ["muted", "No sales data"],
  };
  const [v, label] = map[status] ?? ["muted", status];
  return <Badge variant={v}>{label}</Badge>;
}
