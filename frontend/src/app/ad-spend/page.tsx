"use client";
import { Download, FileUp, Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { BarSeriesChart } from "@/components/charts";
import { DataTable } from "@/components/data";
import { useCan } from "@/components/shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/input";
import { Dialog, EmptyState, Notice, Tabs } from "@/components/ui/misc";
import { del, download, post, put, uploadWithProgress, useApi } from "@/lib/api";
import { ENTITY_COLOR, SERIES, cn, fmt, fmtDate } from "@/lib/utils";

const monthLabel = (m: string) => new Date(`${m}T00:00:00`).toLocaleDateString("en-IN", { month: "short", year: "numeric" });
const today = () => new Date().toISOString().slice(0, 10);
const whole = (v: number | null | undefined) => (v == null ? null : Math.round(v));
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const pad = (n: number) => String(n).padStart(2, "0");
const ymOf = (y: number, m: number) => { const d = new Date(y, m - 1, 1); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}`; };
const PRESETS = [
  { key: "this_month", label: "This month" }, { key: "last_month", label: "Last month" },
  { key: "last_3", label: "Last 3 months" }, { key: "last_6", label: "Last 6 months" }, { key: "last_12", label: "Last 12 months" },
  { key: "this_fy", label: "This financial year (Apr–Mar)" }, { key: "last_fy", label: "Last financial year" },
  { key: "this_year", label: "This calendar year" }, { key: "all", label: "All data" }, { key: "custom", label: "Choose months…" },
];
function presetRange(key: string, dataFrom?: string): [string, string] {
  const now = new Date(); const y = now.getFullYear(), m = now.getMonth() + 1;
  const fyStart = m >= 4 ? y : y - 1;
  switch (key) {
    case "this_month": return [ymOf(y, m), ymOf(y, m)];
    case "last_month": return [ymOf(y, m - 1), ymOf(y, m - 1)];
    case "last_3": return [ymOf(y, m - 2), ymOf(y, m)];
    case "last_12": return [ymOf(y, m - 11), ymOf(y, m)];
    case "this_fy": return [ymOf(fyStart, 4), ymOf(fyStart + 1, 3)];
    case "last_fy": return [ymOf(fyStart - 1, 4), ymOf(fyStart, 3)];
    case "this_year": return [ymOf(y, 1), ymOf(y, 12)];
    case "all": return [dataFrom ? dataFrom.slice(0, 7) : ymOf(y, m - 11), ymOf(y, m)];
    default: return [ymOf(y, m - 5), ymOf(y, m)];
  }
}
function MonthPicker({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const [y, m] = value.split("-").map(Number);
  const thisYear = new Date().getFullYear();
  const years = Array.from({ length: thisYear - 2022 + 2 }, (_, i) => 2022 + i);
  return (
    <div><Label>{label}</Label>
      <div className="flex gap-1">
        <Select aria-label={`${label} month`} value={m} onChange={(e) => onChange(ymOf(y, Number(e.target.value)))}>
          {MONTHS.map((n, i) => <option key={n} value={i + 1}>{n}</option>)}</Select>
        <Select aria-label={`${label} year`} value={y} onChange={(e) => onChange(ymOf(Number(e.target.value), m))}>
          {years.map((yy) => <option key={yy} value={yy}>{yy}</option>)}</Select>
      </div>
    </div>
  );
}

function Stat({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "bad" | "good" }) {
  return (
    <Card className="p-4">
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      <p className={cn("num mt-1 text-2xl font-semibold", tone === "bad" && "text-[var(--status-bad)]", tone === "good" && "text-[var(--status-good)]")}>{value}</p>
      {sub && <p className="mt-0.5 text-[11px] text-muted-foreground">{sub}</p>}
    </Card>
  );
}

export default function AdSpendPage() {
  const can = useCan();
  const [preset, setPreset] = useState("last_6");
  const [custom, setCustom] = useState<[string, string]>(() => presetRange("last_6"));
  const [dataFrom, setDataFrom] = useState<string | undefined>();
  const [from, to] = preset === "custom" ? (custom[0] <= custom[1] ? custom : [custom[1], custom[0]]) : presetRange(preset, dataFrom);
  const { data, error, mutate } = useApi<any>(`/api/ad-spend?from_month=${from}&to_month=${to}`);
  const { data: rech, mutate: mutateR } = useApi<any>("/api/recharges");
  const [tab, setTab] = useState("all");
  const [rcEdit, setRcEdit] = useState<any | null>(null);
  const [wEdit, setWEdit] = useState<any | null>(null);
  useEffect(() => { try { const p = localStorage.getItem("pf.adspend.preset"); if (p) setPreset(p); } catch { /* ignore */ } }, []);
  useEffect(() => { if (data?.data_from) setDataFrom(data.data_from); }, [data?.data_from]);
  const choosePreset = (p: string) => { if (p === "custom") setCustom([from, to]); setPreset(p); try { localStorage.setItem("pf.adspend.preset", p); } catch { /* ignore */ } };
  const [fixing, setFixing] = useState(false);
  const needsReprocess = (data?.platforms ?? []).filter((p: any) => p.has_data && p.totals.spend && p.totals.orders == null && p.totals.revenue == null);
  const runReprocess = async () => {
    setFixing(true);
    try {
      const r: any = await post("/api/imports/reprocess", {});
      const bad = r.results.filter((x: any) => x.status === "error");
      if (bad.length) toast.error(`${bad.length} report(s) could not be re-processed: ${bad[0].error}`);
      else toast.success(`${r.results.length} report(s) re-processed`);
      refresh();
    } catch (e: any) { toast.error(e.message); } finally { setFixing(false); }
  };

  const platforms = data?.platforms ?? [];
  const chartData = useMemo(() => (data?.months ?? []).map((m: any) => ({ ...m, label: monthLabel(m.month) })), [data]);
  const refresh = () => { mutate(); mutateR(); };
  const trackerInput = useRef<HTMLInputElement>(null);
  const [trackerResult, setTrackerResult] = useState<any>(null);
  const [importing, setImporting] = useState(false);
  const importTracker = async (file: File) => {
    setImporting(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const r = await uploadWithProgress("/api/ad-spend/import-tracker", form, () => {});
      setTrackerResult(r);
      refresh();
    } catch (e: any) { toast.error(e.message); }
    finally { setImporting(false); if (trackerInput.current) trackerInput.current.value = ""; }
  };

  const saveRecharge = async () => {
    try {
      const body = { ...rcEdit, amount: Number(rcEdit.amount) };
      if (rcEdit.id) await put(`/api/recharges/${rcEdit.id}`, body); else await post("/api/recharges", body);
      toast.success("Recharge saved"); setRcEdit(null); refresh();
    } catch (e: any) { toast.error(e.message); }
  };
  const saveWallet = async () => {
    try {
      await put(`/api/ad-wallets/${wEdit.key}`, { gst_rate: Number(wEdit.gst_rate), opening_balance: Number(wEdit.opening_balance || 0) });
      toast.success("Saved"); setWEdit(null); refresh();
    } catch (e: any) { toast.error(e.message); }
  };

  if (error) return <Notice tone="danger">{error.message}</Notice>;
  const t = data?.totals;
  const active = platforms.find((p: any) => p.key === tab);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-3">
        <div><Label>Period</Label>
          <Select aria-label="Period" value={preset} onChange={(e) => choosePreset(e.target.value)} className="w-60">
            {PRESETS.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}</Select></div>
        {preset === "custom" ? (
          <>
            <MonthPicker label="From" value={custom[0]} onChange={(v) => setCustom([v, custom[1]])} />
            <MonthPicker label="To" value={custom[1]} onChange={(v) => setCustom([custom[0], v])} />
          </>
        ) : <p className="pb-2 text-sm text-muted-foreground">{monthLabel(`${from}-01`)} – {monthLabel(`${to}-01`)}</p>}
        <div className="ml-auto flex flex-wrap gap-2">
          {can("manage_recharges") && <Button onClick={() => setRcEdit({ recharge_date: today(), ad_platform: "meta_ads", amount: "", payment_mode: "", reference: "", notes: "" })}><Plus /> Add recharge</Button>}
          <Button variant="outline" onClick={() => download("/api/exports/ad-spend-tracker", "PurFerme_Ad_Spend_Tracker.xlsx").catch((e) => toast.error(e.message))}><Download /> Excel</Button>
          {can("manage_recharges") && <>
            <input ref={trackerInput} type="file" accept=".xlsx" className="hidden" onChange={(e) => e.target.files?.[0] && importTracker(e.target.files[0])} />
            <Button variant="outline" disabled={importing} title="Add recharges, wallet settings and ad data from an Ad Spend Tracker Excel file" onClick={() => trackerInput.current?.click()}><FileUp /> {importing ? "Importing…" : "Import tracker"}</Button>
          </>}
          <Button variant="outline" title="Every recharge, wallet setting and imported report row in one Excel file" onClick={() => download("/api/exports/all-data", `PurFerme_All_Data_${today()}.xlsx`).catch((e) => toast.error(e.message))}><Download /> All data (backup)</Button>
        </div>
      </div>

      {needsReprocess.length > 0 && (
        <Notice tone="warning">
          <div className="flex flex-wrap items-center gap-3">
            <span>{needsReprocess.map((p: any) => p.label).join(", ")}: spend is loaded but orders/revenue are missing, so ROAS can’t be shown. These reports were imported before the latest reading rules — re-process them to fill in the values.</span>
            {can("commit_import") && <Button size="sm" disabled={fixing} onClick={runReprocess}>{fixing ? "Re-processing…" : "Re-process now"}</Button>}
          </div>
        </Notice>
      )}
      {t && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Ad spend" value={fmt(t.spend, "inr")} sub={`${monthLabel(data.from)} – ${monthLabel(data.to)} · as in platform reports`} />
          <Stat label="Recharged" value={fmt(t.recharged, "inr")} />
          <Stat label="Wallet balance now" value={fmt(t.wallet_balance, "inr")} tone={t.wallet_balance < 0 ? "bad" : "good"} sub="All platforms" />
          <Stat label="ROAS (attributed)" value={fmt(t.roas, "ratio")} sub={`${fmt(whole(t.orders))} orders · revenue ${fmt(t.revenue, "inr")}`} />
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {platforms.map((p: any) => (
          <Card key={p.key} className={cn("cursor-pointer p-4 transition-colors hover:bg-accent/40", tab === p.key && "ring-2 ring-primary")} onClick={() => setTab(p.key)}>
            <div className="flex items-center justify-between">
              <p className="flex items-center gap-2 text-sm font-semibold"><span className="size-2.5 rounded-full" style={{ background: ENTITY_COLOR[p.key] }} />{p.label}</p>
              {can("manage_recharges") && <button aria-label={`Edit ${p.label} GST and opening balance`} onClick={(e) => { e.stopPropagation(); setWEdit({ ...p }); }} className="rounded p-1 text-muted-foreground hover:bg-accent"><Pencil className="size-3.5" /></button>}
            </div>
            {p.has_data ? (
              <div className="mt-2 grid grid-cols-2 gap-y-1 text-xs">
                <span className="text-muted-foreground">Spend</span><span className="num text-right font-medium">{fmt(p.totals.spend, "inr")}</span>
                <span className="text-muted-foreground">Orders</span><span className="num text-right">{fmt(whole(p.totals.orders))}</span>
                <span className="text-muted-foreground">ROAS</span><span className="num text-right">{fmt(p.totals.roas, "ratio")}</span>
                <span className="text-muted-foreground">Recharged</span><span className="num text-right">{fmt(p.totals.recharged || null, "inr")}</span>
                <span className="text-muted-foreground">Wallet balance</span>
                <span className={cn("num text-right font-semibold", p.wallet_balance < 0 ? "text-[var(--status-bad)]" : "text-[var(--status-good)]")}>{fmt(p.wallet_balance, "inr")}</span>
              </div>
            ) : <p className="mt-3 text-xs text-muted-foreground">No data yet — upload this platform’s ad report.</p>}
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader><CardTitle>Monthly ad spend by platform (₹)</CardTitle></CardHeader>
        <CardContent>
          <BarSeriesChart data={chartData} unit="inr" stacked height={280}
            series={platforms.filter((p: any) => p.has_data).map((p: any) => ({ key: p.key, label: p.label, color: ENTITY_COLOR[p.key] ?? SERIES[7] }))} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 space-y-0">
          <CardTitle>Month by month</CardTitle>
          <Tabs value={tab} onChange={setTab} items={[{ key: "all", label: "All platforms" }, ...platforms.map((p: any) => ({ key: p.key, label: p.label }))]} />
        </CardHeader>
        <CardContent>
          {tab === "all" ? (
            <DataTable search={false} rows={data?.months} rowKey={(r) => r.month} columns={[
              { key: "month", label: "Month", render: (r) => monthLabel(r.month), value: (r) => r.month },
              ...platforms.map((p: any) => ({ key: p.key, label: p.label, unit: "inr" as const })),
              { key: "spend", label: "Total spend", unit: "inr" },
              { key: "recharged", label: "Recharged", unit: "inr" }, { key: "orders", label: "Orders", value: (r) => r.orders, render: (r) => fmt(whole(r.orders)) },
              { key: "revenue", label: "Revenue", unit: "inr" }, { key: "roas", label: "ROAS", unit: "ratio" },
            ]} />
          ) : active && (
            <DataTable search={false} rows={active.rows} rowKey={(r) => r.month} columns={[
              { key: "month", label: "Month", render: (r) => monthLabel(r.month), value: (r) => r.month },
              { key: "spend", label: "Spend", unit: "inr" }, { key: "impressions", label: "Impressions", unit: "num" },
              { key: "clicks", label: "Clicks", unit: "num" }, { key: "ctr", label: "CTR", unit: "pct" }, { key: "cpc", label: "CPC", unit: "inr2" },
              { key: "orders", label: "Orders", value: (r) => r.orders, render: (r) => fmt(whole(r.orders)) }, { key: "revenue", label: "Revenue", unit: "inr" }, { key: "roas", label: "ROAS", unit: "ratio" },
              { key: "cost_per_order", label: "Cost / order", unit: "inr" }, { key: "recharged", label: "Recharged", unit: "inr" },
              { key: "wallet_balance", label: "Wallet balance", value: (r) => r.wallet_balance,
                render: (r) => <span className={r.wallet_balance < 0 ? "text-[var(--status-bad)]" : ""}>{fmt(r.wallet_balance, "inr")}</span> },
            ]} />
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-center justify-between space-y-0">
          <CardTitle>Recharges</CardTitle>
          {can("manage_recharges") && <Button size="sm" variant="outline" onClick={() => setRcEdit({ recharge_date: today(), ad_platform: "meta_ads", amount: "" })}><Plus /> Add</Button>}
        </CardHeader>
        <CardContent>
          {rech?.items?.length ? (
            <DataTable search={false} rows={rech.items} rowKey={(r) => String(r.id)} maxHeight={360} columns={[
              { key: "recharge_date", label: "Date", render: (r) => fmtDate(r.recharge_date) }, { key: "label", label: "Platform" },
              { key: "amount", label: "Amount paid", unit: "inr2" }, { key: "payment_mode", label: "Mode" },
              { key: "reference", label: "Reference" }, { key: "notes", label: "Notes" },
              { key: "id", label: "", render: (r) => can("manage_recharges") && (
                <span className="flex gap-1">
                  <Button size="icon" variant="ghost" aria-label="Edit" onClick={() => setRcEdit({ ...r })}><Pencil /></Button>
                  <Button size="icon" variant="ghost" aria-label="Delete" onClick={async () => { if (confirm("Delete this recharge?")) { await del(`/api/recharges/${r.id}`); refresh(); } }}><Trash2 /></Button>
                </span>) },
            ]} />
          ) : <EmptyState title="No recharges yet">Add each top-up of an ad account here; the wallet balance updates automatically.</EmptyState>}
        </CardContent>
      </Card>
      <p className="text-xs text-muted-foreground">{data?.notes?.join(" ")} Upload new ad reports in <b>Upload Reports</b>; they appear here after import.</p>

      {trackerResult && (
        <Dialog open onClose={() => setTrackerResult(null)} title="Tracker imported">
          <div className="space-y-2 text-sm">
            <p><b>{trackerResult.recharges_added}</b> recharges added{trackerResult.recharges_already_there ? <> · {trackerResult.recharges_already_there} were already in the app</> : null}.</p>
            <p><b>{trackerResult.ad_rows_added}</b> ad data rows added{trackerResult.months_added?.length ? <> for: {trackerResult.months_added.join(", ")}</> : null}.</p>
            {trackerResult.months_already_in_app?.length > 0 && <p className="text-muted-foreground">Already in the app from your uploaded reports (left unchanged): {trackerResult.months_already_in_app.join(", ")}.</p>}
            {trackerResult.wallets_updated?.length > 0 && <p>Wallet settings updated: {trackerResult.wallets_updated.join(", ")}.</p>}
            {trackerResult.skipped_rows?.length > 0 && <div className="text-destructive">Skipped rows:<ul className="list-disc pl-5">{trackerResult.skipped_rows.map((s: string) => <li key={s}>{s}</li>)}</ul></div>}
            {trackerResult.import_id && <p className="text-muted-foreground">The ad rows appear in Import History and can be rolled back there.</p>}
          </div>
        </Dialog>
      )}
      <Dialog open={!!rcEdit} onClose={() => setRcEdit(null)} title={rcEdit?.id ? "Edit recharge" : "Add recharge"}>
        {rcEdit && (
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Date</Label><Input type="date" value={rcEdit.recharge_date} onChange={(e) => setRcEdit({ ...rcEdit, recharge_date: e.target.value })} /></div>
              <div><Label>Platform</Label><Select className="w-full" value={rcEdit.ad_platform} onChange={(e) => setRcEdit({ ...rcEdit, ad_platform: e.target.value })}>
                {Object.entries(rech?.ad_platforms ?? {}).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</Select></div>
              <div><Label>Amount paid (₹)</Label><Input type="number" min="0" step="any" value={rcEdit.amount} onChange={(e) => setRcEdit({ ...rcEdit, amount: e.target.value })} placeholder="e.g. 25000" /></div>
              <div><Label>Payment mode</Label><Select className="w-full" value={rcEdit.payment_mode ?? ""} onChange={(e) => setRcEdit({ ...rcEdit, payment_mode: e.target.value || null })}>
                <option value="">—</option>{["Card", "UPI", "Net banking", "Bank transfer", "Wallet adjustment", "Other"].map((m) => <option key={m}>{m}</option>)}</Select></div>
              <div className="col-span-2"><Label>Reference / invoice no.</Label><Input value={rcEdit.reference ?? ""} onChange={(e) => setRcEdit({ ...rcEdit, reference: e.target.value })} /></div>
              <div className="col-span-2"><Label>Notes</Label><Input value={rcEdit.notes ?? ""} onChange={(e) => setRcEdit({ ...rcEdit, notes: e.target.value })} /></div>
            </div>
            <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setRcEdit(null)}>Cancel</Button>
              <Button onClick={saveRecharge} disabled={!rcEdit.amount || Number(rcEdit.amount) <= 0 || !rcEdit.recharge_date}>Save</Button></div>
          </div>
        )}
      </Dialog>
      <Dialog open={!!wEdit} onClose={() => setWEdit(null)} title={`${wEdit?.label ?? ""} — GST & opening balance`}>
        {wEdit && (
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <div><Label>GST added to spend in the wallet (%)</Label><Input type="number" step="any" value={wEdit.gst_rate} onChange={(e) => setWEdit({ ...wEdit, gst_rate: e.target.value })} /></div>
              <div><Label>Wallet balance before {data?.data_from ? monthLabel(data.data_from) : "first month"} (₹)</Label><Input type="number" step="any" value={wEdit.opening_balance} onChange={(e) => setWEdit({ ...wEdit, opening_balance: e.target.value })} /></div>
            </div>
            <p className="text-xs text-muted-foreground">Used only for the wallet balance: recharges include GST, report spend does not. Set 0 if this platform's wallet is charged without GST.</p>
            <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setWEdit(null)}>Cancel</Button><Button onClick={saveWallet}>Save</Button></div>
          </div>
        )}
      </Dialog>
      {!platforms.some((p: any) => p.has_data) && data && <Badge variant="muted">No ad data yet</Badge>}
    </div>
  );
}
