"use client";
import Link from "next/link";
import { useState } from "react";
import { DataTable } from "@/components/data";
import { ChartCard, Notes } from "@/components/views/common";
import { Badge } from "@/components/ui/badge";
import { Notice, Tabs } from "@/components/ui/misc";
import { useApi } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { fmt } from "@/lib/utils";

const LEVELS = [
  { key: "campaign", label: "Campaigns" }, { key: "ad_group", label: "Ad groups / sets" }, { key: "ad", label: "Ads" },
  { key: "keyword", label: "Keywords" }, { key: "search_term", label: "Search terms" }, { key: "product", label: "Advertised products" },
] as const;

const SEV: Record<string, "danger" | "warning" | "muted" | "success"> = { high: "danger", medium: "warning", low: "muted", positive: "success" };

export default function CampaignsPage() {
  const f = useFilters();
  const [level, setLevel] = useState<string>("campaign");
  const { data, isLoading, error } = useApi<any>(`/api/analytics/campaigns?${f.query}&level=${level}`);
  if (error) return <Notice tone="danger">{error.message}</Notice>;
  const extra: Record<string, { key: string; label: string }[]> = {
    ad_group: [{ key: "ad_group_name", label: "Ad group" }], ad: [{ key: "ad_group_name", label: "Ad set" }, { key: "ad_name", label: "Ad" }],
    keyword: [{ key: "keyword", label: "Keyword" }, { key: "match_type", label: "Match" }],
    search_term: [{ key: "search_term", label: "Search term" }, { key: "keyword", label: "Targeting" }], product: [{ key: "product_ref", label: "Product" }],
  };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Tabs value={level} onChange={setLevel} items={LEVELS as any} />
        <Link href="/settings#targets" className="text-xs text-primary underline">Configure performance targets</Link>
      </div>
      <Notes notes={data?.notes} />
      {data && !data.levels_with_data.includes(level) && level !== "campaign" && <Notice>No {level.replace("_", " ")}-level reports in this period.</Notice>}
      <ChartCard title="Performance" description="Each level comes from its own report; levels are never added together">
        <DataTable loading={isLoading} rows={data?.rows} initialSort={{ key: "spend", dir: "desc" }} columns={[
          { key: "campaign_name", label: "Campaign" },
          ...(extra[level] ?? []).map((c) => ({ key: c.key, label: c.label })),
          { key: "ad_platform_label", label: "Platform" }, { key: "channel_label", label: "Destination" },
          { key: "campaign_status", label: "Status" },
          { key: "spend", label: "Spend", unit: "inr" }, { key: "impressions", label: "Impr.", unit: "num" }, { key: "clicks", label: "Clicks", unit: "num" },
          { key: "ctr", label: "CTR", unit: "pct" }, { key: "cpc", label: "CPC", unit: "inr2" }, { key: "attributed_orders", label: "Orders", unit: "num" },
          { key: "cvr", label: "CVR", unit: "pct" }, { key: "cpo", label: "CPO", unit: "inr2" }, { key: "attributed_revenue", label: "Attr. revenue", unit: "inr" },
          { key: "roas", label: "ROAS", unit: "ratio" }, { key: "acos", label: "ACOS", unit: "pct" },
          { key: "roas_change_pct", label: "ROAS trend", value: (r) => r.roas_change_pct, render: (r) => r.roas_change_pct == null ? "—" :
            <span className={r.roas_change_pct >= 0 ? "text-[var(--status-good)]" : "text-[var(--status-bad)]"}>{r.roas_change_pct >= 0 ? "▲" : "▼"} {fmt(Math.abs(r.roas_change_pct), "pct")}</span> },
          { key: "indicators", label: "Signals", value: (r) => r.indicators.map((i: any) => i.label).join(" "),
            render: (r) => <div className="flex gap-1">{r.indicators.map((i: any) => <Badge key={i.code} variant={SEV[i.severity]}>{i.label}</Badge>)}</div> },
        ]} />
      </ChartCard>
    </div>
  );
}
