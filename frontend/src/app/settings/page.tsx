"use client";
import { RefreshCw, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { DataTable } from "@/components/data";
import { useCan } from "@/components/shell";
import { ChartCard, Status } from "@/components/views/common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Label, Select } from "@/components/ui/input";
import { Notice, Tabs } from "@/components/ui/misc";
import { del, post, put, useApi } from "@/lib/api";
import { authMode } from "@/lib/supabase";
import { fmtDateTime } from "@/lib/utils";

const TABS = [{ key: "password", label: "My password" }, { key: "rules", label: "Financial & inventory rules" }, { key: "channels", label: "Campaign → channel" }, { key: "targets", label: "Performance targets" },
  { key: "sheets", label: "Google Sheets" }, { key: "users", label: "Users & roles" }, { key: "audit", label: "Audit log" }, { key: "data", label: "Data retention" }] as const;

export default function SettingsPage() {
  const [tab, setTab] = useState<string>(authMode === "local" ? "password" : "rules");
  useEffect(() => { const h = window.location.hash.slice(1); if (TABS.some((t) => t.key === h)) setTab(h); }, []);
  const can = useCan();
  return (
    <div className="space-y-4">
      <Tabs value={tab} onChange={(t) => { setTab(t); history.replaceState(null, "", `#${t}`); }} items={TABS.filter((t) => (!["users", "audit"].includes(t.key) || can("manage_users")) && (t.key !== "password" || authMode === "local")) as any} />
      {!can("manage_settings") && <Notice>Read-only: only administrators can change settings.</Notice>}
      {tab === "password" && <MyPassword />}
      {tab === "rules" && <Rules />}
      {tab === "channels" && <ChannelRules />}
      {tab === "targets" && <Targets />}
      {tab === "sheets" && <Sheets />}
      {tab === "users" && <Users />}
      {tab === "audit" && <Audit />}
      {tab === "data" && <Retention />}
    </div>
  );
}

const numOrNull = (v: string) => (v === "" ? null : Number(v));

function Rules() {
  const can = useCan();
  const { data, mutate } = useApi<any>("/api/settings");
  const [fin, setFin] = useState<any>(null);
  const [inv, setInv] = useState<any>(null);
  const [fx, setFx] = useState("");
  useEffect(() => { if (data) { setFin(data.financial_rules); setInv(data.inventory); setFx(Object.entries(data.fx_rates ?? {}).map(([k, v]) => `${k}=${v}`).join(", ")); } }, [data]);
  if (!fin || !inv) return null;
  const save = async () => {
    try {
      await put("/api/settings/financial_rules", fin);
      await put("/api/settings/inventory", inv);
      const rates = Object.fromEntries(fx.split(",").map((s) => s.trim()).filter(Boolean).map((s) => { const [k, v] = s.split("="); return [k.trim().toUpperCase(), Number(v)]; }));
      await put("/api/settings/fx_rates", rates);
      toast.success("Settings saved"); mutate();
    } catch (e: any) { toast.error(e.message); }
  };
  const ch = (c: string, k: string, v: any) => setFin({ ...fin, channels: { ...fin.channels, [c]: { ...fin.channels[c], [k]: v } } });
  return (
    <div className="space-y-4">
      <ChartCard title="Revenue & GST" description="How revenue is measured in KPIs and profitability">
        <div className="grid gap-3 md:grid-cols-3">
          <div><Label>Revenue basis</Label><Select className="w-full" value={fin.revenue_basis} onChange={(e) => setFin({ ...fin, revenue_basis: e.target.value })}>
            <option value="net_sales">Net sales (after discounts / refunds)</option><option value="gross_sales">Gross sales</option></Select></div>
          <div><Label>Default GST rate % (when product rate unknown)</Label><Input type="number" value={fin.default_gst_rate ?? ""} onChange={(e) => setFin({ ...fin, default_gst_rate: numOrNull(e.target.value) })} placeholder="unknown" /></div>
          <div><Label>Currency conversion to INR (e.g. USD=84.2)</Label><Input value={fx} onChange={(e) => setFx(e.target.value)} placeholder="none configured" /></div>
        </div>
        <div className="mt-4 overflow-auto"><table className="w-full text-xs">
          <thead><tr className="text-left text-muted-foreground"><th className="py-2">Channel</th><th>Prices include GST</th><th>Brand realisation %</th><th>Payment fee %</th><th>Shipping cost / order</th><th>Packaging / order</th></tr></thead>
          <tbody>{Object.entries(fin.channels).map(([c, r]: any) => (
            <tr key={c} className="border-t">
              <td className="py-2 font-medium capitalize">{c}</td>
              <td><input type="checkbox" checked={!!r.prices_include_gst} onChange={(e) => ch(c, "prices_include_gst", e.target.checked)} /></td>
              {(["realisation_pct", "payment_fee_pct", "shipping_cost_per_order", "packaging_cost_per_order"] as const).map((k) => (
                <td key={k} className="pr-2"><Input className="h-8 w-28" type="number" step="any" value={r[k] ?? ""} placeholder="—" onChange={(e) => ch(c, k, numOrNull(e.target.value))} /></td>
              ))}
            </tr>))}</tbody>
        </table></div>
        <p className="mt-2 text-[11px] text-muted-foreground">Realisation % converts consumer-facing sales (e.g. Instamart GMV) into the brand’s revenue. Costs left blank are not estimated, and profitability is shown as provisional.</p>
      </ChartCard>
      <ChartCard title="Inventory & replenishment">
        <div className="grid gap-3 md:grid-cols-4">
          {([["velocity_window_days", "Sales velocity window (days)"], ["lead_time_days", "Supplier lead time (days)"], ["safety_stock_days", "Safety stock (days)"], ["low_cover_days", "Low-stock alert below (days of cover)"]] as const).map(([k, l]) => (
            <div key={k}><Label>{l}</Label><Input type="number" value={inv[k]} onChange={(e) => setInv({ ...inv, [k]: Number(e.target.value) })} /></div>
          ))}
        </div>
      </ChartCard>
      {can("manage_settings") && <Button onClick={save}>Save settings</Button>}
    </div>
  );
}

function ChannelRules() {
  const can = useCan();
  const { data, mutate } = useApi<any>("/api/channel-rules");
  const [r, setR] = useState({ ad_platform: "meta_ads", match_type: "name_contains", pattern: "", sales_channel: "shopify", priority: 100 });
  const add = async () => { try { await post("/api/channel-rules", r); setR({ ...r, pattern: "" }); mutate(); toast.success("Rule added"); } catch (e: any) { toast.error(e.message); } };
  return (
    <ChartCard title="Campaign → sales channel rules" description="Meta Ads and Google Ads can drive sales to any channel. Spend is attributed to a channel only through these rules (first matching rule by priority); otherwise it is reported as unassigned. Amazon, Flipkart and Instamart ads map to their own marketplace automatically.">
      {can("manage_settings") && (
        <div className="mb-4 flex flex-wrap items-end gap-2">
          <div><Label>Ad platform</Label><Select value={r.ad_platform} onChange={(e) => setR({ ...r, ad_platform: e.target.value })}>{data && Object.entries(data.ad_platforms).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</Select></div>
          <div><Label>Match</Label><Select value={r.match_type} onChange={(e) => setR({ ...r, match_type: e.target.value })}>
            <option value="name_contains">Campaign name contains</option><option value="name_regex">Campaign name regex</option><option value="campaign_id">Campaign ID equals</option><option value="account_id">Account ID equals</option><option value="all">All campaigns</option></Select></div>
          <div><Label>Pattern</Label><Input value={r.pattern} onChange={(e) => setR({ ...r, pattern: e.target.value })} placeholder="e.g. shopify" /></div>
          <div><Label>Sales channel</Label><Select value={r.sales_channel} onChange={(e) => setR({ ...r, sales_channel: e.target.value })}>{data && Object.entries(data.sales_channels).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</Select></div>
          <div><Label>Priority</Label><Input type="number" className="w-24" value={r.priority} onChange={(e) => setR({ ...r, priority: Number(e.target.value) })} /></div>
          <Button onClick={add} disabled={r.match_type !== "all" && !r.pattern}>Add rule</Button>
        </div>
      )}
      <DataTable search={false} rows={data?.items} rowKey={(x) => String(x.id)} columns={[
        { key: "priority", label: "Priority", unit: "num" }, { key: "ad_platform", label: "Ad platform" }, { key: "match_type", label: "Match" },
        { key: "pattern", label: "Pattern" }, { key: "sales_channel", label: "Channel" },
        { key: "id", label: "", render: (x) => can("manage_settings") && <Button size="icon" variant="ghost" aria-label="Delete rule" onClick={async () => { await del(`/api/channel-rules/${x.id}`); mutate(); }}><Trash2 /></Button> },
      ]} empty="No rules yet — Meta and Google spend is unassigned." />
    </ChartCard>
  );
}

const TARGET_LABELS: Record<string, string> = { target_roas: "Target ROAS", max_acos: "Max ACOS %", min_ctr: "Min CTR %", min_cvr: "Min CVR %", max_cpc: "Max CPC ₹",
  min_spend_for_evaluation: "Min spend to evaluate ₹", roas_decline_pct: "Flag ROAS drop ≥ %", cpc_increase_pct: "Flag CPC rise ≥ %", scale_roas_multiplier: "Scaling: ROAS ≥ target ×" };

function Targets() {
  const can = useCan();
  const { data, mutate } = useApi<any>("/api/performance-targets");
  const [rows, setRows] = useState<any[]>([]);
  useEffect(() => { if (data) setRows(data.items); }, [data]);
  const save = async (row: any) => { try { await put(`/api/performance-targets/${row.ad_platform}`, row); toast.success(`${row.label} targets saved`); mutate(); } catch (e: any) { toast.error(e.message); } };
  return (
    <ChartCard title="Performance targets per advertising platform" description="Campaign signals (high spend / low conversions, declining ROAS, rising CPC, low CTR, high ACOS, scaling potential) are evaluated only for targets you set here. Leave blank to switch a signal off.">
      <div className="overflow-auto"><table className="w-full text-xs">
        <thead><tr className="text-left text-muted-foreground"><th className="py-2">Platform</th>{data?.fields.map((f: string) => <th key={f} className="px-1">{TARGET_LABELS[f]}</th>)}<th /></tr></thead>
        <tbody>{rows.map((row, i) => (
          <tr key={row.ad_platform} className="border-t">
            <td className="py-2 pr-2 font-medium">{row.label}</td>
            {data.fields.map((f: string) => <td key={f} className="px-1"><Input className="h-8 w-24" type="number" step="any" value={row[f] ?? ""} placeholder="—" disabled={!can("manage_settings")}
              onChange={(e) => setRows(rows.map((r, j) => (j === i ? { ...r, [f]: e.target.value === "" ? null : e.target.value } : r)))} /></td>)}
            <td>{can("manage_settings") && <Button size="sm" variant="outline" onClick={() => save(row)}>Save</Button>}</td>
          </tr>))}</tbody>
      </table></div>
    </ChartCard>
  );
}

function Sheets() {
  const can = useCan();
  const { data, mutate } = useApi<any>("/api/sheets/status", { refreshInterval: 10000 });
  const [sid, setSid] = useState("");
  const [auto, setAuto] = useState(true);
  useEffect(() => { if (data) { setSid(data.spreadsheet_id ?? ""); setAuto(data.auto_sync); } }, [data]);
  const sync = async (retry = false) => { try { const r: any = await post(`/api/sheets/sync${retry ? "?retry=true" : ""}`); if (r?.run_status) { r.run_status === "success" ? toast.success("Google Sheet updated") : toast.error(`Sync ${r.run_status}: ${r.last_run?.error || "see the status below"}`); } else toast.success("Sync started"); setTimeout(() => mutate(), 3000); } catch (e: any) { toast.error(e.message); } };
  if (!data) return null;
  return (
    <div className="space-y-4">
      {!data.configured && <Notice tone="warning">No Google service account is configured on the server. Set GOOGLE_SERVICE_ACCOUNT_JSON or GOOGLE_SERVICE_ACCOUNT_FILE in the backend environment (see docs/GOOGLE_SHEETS.md). Credentials are never sent to the browser.</Notice>}
      {data.service_account_email && <Notice>Share your master spreadsheet with <b>{data.service_account_email}</b> as Editor.</Notice>}
      <ChartCard title="Master spreadsheet" description="PostgreSQL stays the source of truth; every sync rewrites the 16 managed tabs (other tabs are untouched).">
        <div className="flex flex-wrap items-end gap-2">
          <div className="min-w-80 flex-1"><Label>Spreadsheet URL or ID</Label><Input value={sid} onChange={(e) => setSid(e.target.value)} placeholder="https://docs.google.com/spreadsheets/d/…" /></div>
          <label className="flex items-center gap-2 pb-2 text-sm"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> Sync automatically after imports</label>
          {can("manage_settings") && <Button onClick={async () => { try { await put("/api/sheets/config", { spreadsheet_id: sid || null, auto_sync: auto }); toast.success("Saved"); mutate(); } catch (e: any) { toast.error(e.message); } }}>Save</Button>}
          {can("sheets_sync") && <Button variant="outline" onClick={() => sync()}><RefreshCw /> Sync now</Button>}
        </div>
      </ChartCard>
      <div className="grid gap-4 md:grid-cols-2">
        <ChartCard title="Last synchronisation">
          {data.last_run ? (
            <div className="space-y-1 text-xs">
              <p className="flex items-center gap-2"><Badge variant={data.last_run.status === "success" ? "success" : data.last_run.status === "failed" ? "danger" : "muted"}>{data.last_run.status}</Badge>{data.last_run.trigger} · {fmtDateTime(data.last_run.started_at)}</p>
              {data.last_run.error && <pre className="max-h-40 overflow-auto whitespace-pre-wrap rounded bg-muted p-2 text-[11px]">{data.last_run.error}</pre>}
              {data.last_run.status === "failed" && can("sheets_sync") && <Button size="sm" onClick={() => sync(true)}>Retry</Button>}
            </div>
          ) : <p className="text-xs text-muted-foreground">Never synchronised.</p>}
        </ChartCard>
        <ChartCard title="Last successful synchronisation">
          {data.last_success ? <div className="text-xs"><p>{fmtDateTime(data.last_success.finished_at)}</p>
            <ul className="mt-2 grid grid-cols-2 gap-x-4 text-muted-foreground">{Object.entries(data.last_success.tabs ?? {}).map(([t, n]: any) => <li key={t}>{t}: {n} rows</li>)}</ul></div>
            : <p className="text-xs text-muted-foreground">—</p>}
        </ChartCard>
      </div>
    </div>
  );
}

function Users() {
  const { data, mutate } = useApi<any>("/api/users");
  const [nu, setNu] = useState({ email: "", full_name: "", role: "management" });
  const [shown, setShown] = useState<{ email: string; temporary_password: string } | null>(null);
  const upd = async (id: string, body: any) => { try { await put(`/api/users/${id}`, body); mutate(); toast.success("User updated"); } catch (e: any) { toast.error(e.message); } };
  const add = async () => { try { const r: any = await post("/api/users", nu); setShown(r); setNu({ email: "", full_name: "", role: "management" }); mutate(); } catch (e: any) { toast.error(e.message); } };
  const reset = async (id: string) => { if (!confirm("Create a new temporary password for this user?")) return; try { setShown(await post(`/api/users/${id}/reset-password`)); } catch (e: any) { toast.error(e.message); } };
  return (
    <div className="space-y-4">
      {authMode === "local" && (
        <ChartCard title="Add a user" description="They sign in with their email and the temporary password shown once, then change it in Settings → My password.">
          <div className="flex flex-wrap items-end gap-2">
            <div><Label>Email</Label><Input type="email" value={nu.email} onChange={(e) => setNu({ ...nu, email: e.target.value })} /></div>
            <div><Label>Name</Label><Input value={nu.full_name} onChange={(e) => setNu({ ...nu, full_name: e.target.value })} /></div>
            <div><Label>Role</Label><Select value={nu.role} onChange={(e) => setNu({ ...nu, role: e.target.value })}>{(data?.roles ?? []).map((r: string) => <option key={r}>{r}</option>)}</Select></div>
            <Button onClick={add} disabled={!nu.email.includes("@")}>Add user</Button>
          </div>
          {shown && <Notice className="mt-3"><p>Temporary password for <b>{shown.email}</b>: <code className="rounded bg-muted px-1.5 py-0.5 text-sm">{shown.temporary_password}</code></p><p>Copy it now — it is not shown again.</p></Notice>}
        </ChartCard>
      )}
      <ChartCard title="Users" description="Administrator: everything · Marketing: advertising, recharges & uploads · Operations: sales, products, inventory & uploads · Management: read-only dashboards and reports.">
        <DataTable rows={data?.items} rowKey={(u) => u.id} columns={[
          { key: "email", label: "Email" }, { key: "full_name", label: "Name" },
          { key: "role", label: "Role", render: (u) => <Select className="h-8 text-xs" value={u.role} onChange={(e) => upd(u.id, { role: e.target.value })}>{data.roles.map((r: string) => <option key={r}>{r}</option>)}</Select> },
          { key: "is_active", label: "Active", render: (u) => <input type="checkbox" checked={u.is_active} onChange={(e) => upd(u.id, { is_active: e.target.checked })} aria-label="Active" /> },
          { key: "last_seen_at", label: "Last seen", render: (u) => fmtDateTime(u.last_seen_at) },
          ...(authMode === "local" ? [{ key: "reset", label: "", render: (u: any) => <Button size="sm" variant="outline" onClick={() => reset(u.id)}>Reset password</Button> }] : []),
        ]} />
      </ChartCard>
    </div>
  );
}

function MyPassword() {
  const [cur, setCur] = useState("");
  const [nw, setNw] = useState("");
  const save = async () => { try { await post("/api/auth/change-password", { current_password: cur, new_password: nw }); toast.success("Password changed"); setCur(""); setNw(""); } catch (e: any) { toast.error(e.message); } };
  return (
    <ChartCard title="Change my password" description="At least 10 characters with upper- and lower-case letters and a number.">
      <div className="flex flex-wrap items-end gap-2">
        <div><Label>Current password</Label><Input type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} /></div>
        <div><Label>New password</Label><Input type="password" autoComplete="new-password" value={nw} onChange={(e) => setNw(e.target.value)} /></div>
        <Button onClick={save} disabled={!cur || !nw}>Change password</Button>
      </div>
    </ChartCard>
  );
}

function Audit() {
  const { data } = useApi<any>("/api/audit-logs?limit=500");
  return (
    <ChartCard title="Audit log" description="Uploads, imports, rollbacks, settings and user changes">
      <DataTable rows={data?.items} rowKey={(a) => String(a.id)} columns={[
        { key: "created_at", label: "When", render: (a) => fmtDateTime(a.created_at) }, { key: "user_email", label: "User" }, { key: "action", label: "Action", render: (a) => <Status status={a.action} /> },
        { key: "entity", label: "Entity" }, { key: "entity_id", label: "ID" }, { key: "details", label: "Details", value: (a) => JSON.stringify(a.details ?? ""), className: "max-w-96 truncate text-muted-foreground" },
        { key: "ip_address", label: "IP" },
      ]} />
    </ChartCard>
  );
}

function Retention() {
  const can = useCan();
  const [days, setDays] = useState(365);
  const [auditDays, setAuditDays] = useState(730);
  return (
    <div className="space-y-4">
      <ChartCard title="Original report files" description="Original uploads are kept in storage for audit and re-processing. Purging removes the files only; imported data and history remain, but purged imports cannot be re-previewed.">
        <div className="flex items-end gap-2">
          <div><Label>Delete files older than (days, min 30)</Label><Input type="number" value={days} onChange={(e) => setDays(Number(e.target.value))} className="w-40" /></div>
          <Button variant="destructive" disabled={!can("manage_settings")} onClick={async () => {
            if (!confirm(`Permanently delete original files older than ${days} days?`)) return;
            try { const r: any = await post("/api/admin/purge-raw-files", { raw_file_days: days }); toast.success(`${r.removed_files} files removed`); } catch (e: any) { toast.error(e.message); }
          }}>Purge files</Button>
        </div>
      </ChartCard>
      <ChartCard title="Audit log retention">
        <div className="flex items-end gap-2">
          <div><Label>Delete entries older than (days, min 90)</Label><Input type="number" value={auditDays} onChange={(e) => setAuditDays(Number(e.target.value))} className="w-40" /></div>
          <Button variant="destructive" disabled={!can("manage_settings")} onClick={async () => {
            if (!confirm(`Delete audit entries older than ${auditDays} days?`)) return;
            try { const r: any = await post("/api/admin/purge-audit-logs", { raw_file_days: auditDays }); toast.success(`${r.deleted} entries deleted`); } catch (e: any) { toast.error(e.message); }
          }}>Purge audit log</Button>
        </div>
      </ChartCard>
      <Notice>Customer personal data is not stored: Shopify customer emails are replaced by a salted hash used only for repeat-purchase analysis. Database backups are handled by Supabase (daily, plan dependent) — see docs/DEPLOYMENT.md.</Notice>
    </div>
  );
}
