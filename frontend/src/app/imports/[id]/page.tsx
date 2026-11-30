"use client";
import { Check, Download, RotateCcw, X } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { useCan } from "@/components/shell";
import { ChartCard, Status } from "@/components/views/common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/input";
import { Dialog, Notice } from "@/components/ui/misc";
import { ApiError, download, post, useApi } from "@/lib/api";
import { fmt, fmtDate, fmtDateTime } from "@/lib/utils";

function Stat({ label, value, tone }: { label: string; value: React.ReactNode; tone?: "warn" | "bad" }) {
  return (
    <Card className="p-3">
      <p className="text-[11px] text-muted-foreground">{label}</p>
      <p className={`num text-lg font-semibold leading-snug ${tone === "bad" ? "text-[var(--status-bad)]" : tone === "warn" ? "text-[var(--status-warn)]" : ""}`}>{value}</p>
    </Card>
  );
}

export default function ImportDetail() {
  const { id } = useParams<{ id: string }>();
  const can = useCan();
  const { data: imp, mutate, error } = useApi<any>(`/api/imports/${id}`);
  const { data: templates } = useApi<any>("/api/templates");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<null | { code: string; message: string }>(null);
  const [mapOpen, setMapOpen] = useState(false);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const p = imp?.preview ?? {};

  const act = async (fn: () => Promise<any>, ok: string) => {
    setBusy(true);
    try { const r = await fn(); await mutate(); toast.success(ok); return r; }
    catch (e: any) {
      const d = (e as ApiError).detail as any;
      if (d?.code === "duplicate_file" || d?.code === "range_conflict") setConfirm({ code: d.code, message: e.message });
      else toast.error(e.message);
    } finally { setBusy(false); }
  };
  const commit = (opts: Record<string, boolean> = {}) => act(() => post(`/api/imports/${id}/commit`, opts), "Report imported");

  if (error) return <Notice tone="danger">{error.message}</Notice>;
  if (!imp) return <p className="text-sm text-muted-foreground">Loading…</p>;
  const committable = ["ready", "needs_review", "duplicate_file"].includes(imp.status);
  const committed = ["committed", "partial"].includes(imp.status);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link href="/imports" className="text-xs text-primary underline">← Import history</Link>
          <h2 className="mt-1 font-serif text-xl font-semibold">{imp.file_name}{imp.sheet_name && <span className="text-muted-foreground"> · {imp.sheet_name}</span>}</h2>
          <p className="text-xs text-muted-foreground">{imp.archive_path} · {(imp.file_size / 1024).toFixed(1)} KB · checksum {imp.checksum.slice(0, 12)} · uploaded {fmtDateTime(imp.uploaded_at)} by {imp.uploaded_by}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Status status={imp.status} />
          {committable && can("commit_import") && <Button disabled={busy} onClick={() => commit()}><Check /> Approve and import</Button>}
          {!committed && imp.status !== "rejected" && can("commit_import") && <Button variant="outline" disabled={busy} onClick={() => act(() => post(`/api/imports/${id}/reject`), "Import rejected")}><X /> Reject</Button>}
          {committed && can("rollback_import") && <Button variant="destructive" disabled={busy} onClick={() => confirmRollback(() => act(() => post(`/api/imports/${id}/rollback`), "Import rolled back"))}><RotateCcw /> Roll back</Button>}
        </div>
      </div>

      {imp.error_details && <Notice tone="danger">{imp.error_details}</Notice>}
      {p.report_issues?.map((x: string, i: number) => <Notice key={i} tone="warning">{x}</Notice>)}
      {p.info?.map((x: string, i: number) => <Notice key={`i${i}`}>{x}</Notice>)}
      {p.ambiguous && <Notice tone="warning">Two report types matched almost equally. Confirm the report type below before importing.</Notice>}
      {p.duplicate_file_of && !committed && (
        <Notice tone="warning">
          <p>This exact file (same content, whatever its name) was already imported. Importing it again changes nothing.</p>
          <p>If that earlier import was a mistake, open it and click <b>Roll back</b>, then come back here and click <b>Approve and import</b>.</p>
          <p className="flex flex-wrap gap-2 pt-1">
            <Link href={`/imports/${p.duplicate_file_of}`} className="font-medium underline">Open the earlier import</Link>
          </p>
        </Notice>
      )}
      {p.range_conflict_count > 0 && <Notice tone="warning">{p.range_conflict_count} existing records cover a period that only partly overlaps this report ({p.range_conflicts.map((c: any) => `${c.period_start}–${c.period_end}`).slice(0, 3).join(", ")}). Importing will replace them only if you confirm.</Notice>}
      {p.supersedes_records > 0 && <Notice>{p.supersedes_records} existing records from a shorter report for the same period will be replaced by this more complete report.</Notice>}
      {p.verification === "unverified" && <Notice tone="warning">The “{p.template_name}” template has not yet been validated against an original platform file. Check the mapped columns below.</Notice>}

      {p.identified !== false ? (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
            <Stat label="Platform" value={<span className="text-sm">{p.platform_label}</span>} />
            <Stat label="Report type" value={<span className="text-sm">{p.template_name}</span>} />
            <Stat label="Period" value={<span className="text-sm">{p.date_range ? `${fmtDate(p.date_range[0])} – ${fmtDate(p.date_range[1])}` : "—"}</span>} />
            <Stat label="Rows in file" value={fmt(p.total_rows)} />
            <Stat label="New / updated / unchanged" value={committed ? `${imp.inserted_records} / ${imp.updated_records} / ${imp.unchanged_records}` : `${p.new_records ?? 0} / ${p.updated_records ?? 0} / ${p.unchanged_records ?? 0}`} />
            <Stat label="Duplicates in file" value={fmt(p.duplicate_rows_in_file)} tone={p.duplicate_rows_in_file ? "warn" : undefined} />
            <Stat label="Errors / warnings" value={`${p.error_count ?? 0} / ${p.warning_count ?? 0}`} tone={p.error_count ? "bad" : undefined} />
            <Stat label="Rows without product mapping" value={fmt(p.missing_product_rows)} tone={p.missing_product_rows ? "warn" : undefined} />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <ChartCard title="Column mapping" description={`Header found on row ${(p.header_row ?? 0) + 1} · confidence ${Math.round((p.confidence ?? 0) * 100)}% · ${p.dataset} at ${p.granularity} level`}>
              <table className="w-full text-xs"><tbody>
                {Object.entries(p.mapped_columns ?? {}).map(([f, m]: any) => (
                  <tr key={f} className="border-t"><td className="py-1.5 pr-2 text-muted-foreground">{m.label}</td><td className="font-medium">{m.header}</td></tr>
                ))}
              </tbody></table>
              {p.unmapped_columns?.length > 0 && <p className="mt-3 text-xs text-muted-foreground"><b>Not used:</b> {p.unmapped_columns.join(", ")}</p>}
              {p.unmapped_fields?.length > 0 && <p className="mt-1 text-xs text-muted-foreground"><b>Not found in this file (shown as unavailable):</b> {p.unmapped_fields.join(", ")}</p>}
            </ChartCard>
            {!committed && <ChartCard title="Report type & period">
              <div className="space-y-4">
                {can("commit_import") && !committed && (
                  <div className="space-y-1">
                    <Label>Report type (template)</Label>
                    <Select className="w-full" value={p.template_key ?? ""} disabled={busy}
                      onChange={(e) => act(() => post(`/api/imports/${id}/template`, { template_key: e.target.value }), "Template applied")}>
                      <option value="" disabled>Choose a template…</option>
                      {templates?.items.filter((t: any) => t.is_active).map((t: any) => <option key={t.key} value={t.key}>{t.name} ({t.verification})</option>)}
                    </Select>
                    <p className="text-[11px] text-muted-foreground">Best matches: {(p.alternatives ?? []).slice(0, 3).map((a: any) => `${a.name} ${Math.round(a.score * 100)}%`).join(" · ") || "—"}</p>
                  </div>
                )}
                {can("commit_import") && !committed && (p.date_mode !== "daily" || imp.status === "needs_period") && (
                  <div className="space-y-1">
                    <Label>Report period {p.period_source && <Badge variant="muted">{p.period_source}</Badge>}</Label>
                    <div className="flex flex-wrap gap-2">
                      <Input type="date" value={start} onChange={(e) => setStart(e.target.value)} className="w-40" aria-label="Period start" />
                      <Input type="date" value={end} onChange={(e) => setEnd(e.target.value)} className="w-40" aria-label="Period end" />
                      <Button variant="outline" disabled={!start || !end || busy} onClick={() => act(() => post(`/api/imports/${id}/period`, { start, end }), "Period set")}>Set period</Button>
                    </div>
                  </div>
                )}
                {can("commit_import") && !committed && <Button variant="outline" onClick={() => setMapOpen(true)}>Map columns manually…</Button>}
              </div>
            </ChartCard>}
          </div>
          {p.missing_products?.length > 0 && (
            <ChartCard title="Products not in the Product Master" description="Rows are imported; link these identifiers in Product Master to include them in product analytics">
              <div className="flex flex-wrap gap-1">{p.missing_products.slice(0, 40).map((m: any) => <Badge key={m.ref} variant="outline" title={m.name ?? ""}>{m.ref} · {m.rows}</Badge>)}</div>
            </ChartCard>
          )}
          <SampleRecords rows={p.sample_records} />
        </>
      ) : (
        <Card className="space-y-3 p-5">
          <p className="text-sm font-medium">This report format is not recognised.</p>
          <p className="text-xs text-muted-foreground">Detected columns: {p.detected_columns?.join(", ") || "none"}. Map its columns once — the mapping is saved as a reusable template and future uploads in this format are identified automatically.</p>
          {can("commit_import") && <Button onClick={() => setMapOpen(true)}>Map columns</Button>}
        </Card>
      )}
      <ErrorList imp={imp} />
      {mapOpen && <MappingDialog imp={imp} onClose={() => setMapOpen(false)} onDone={() => { setMapOpen(false); mutate(); }} />}
      <Dialog open={!!confirm} onClose={() => setConfirm(null)} title="Confirm import">
        <p className="text-sm">{confirm?.message}</p>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="outline" onClick={() => setConfirm(null)}>Cancel</Button>
          <Button onClick={() => { const c = confirm!.code; setConfirm(null); commit(c === "duplicate_file" ? { force_duplicate: true } : { replace_overlapping: true, force_duplicate: true }); }}>Import anyway</Button>
        </div>
      </Dialog>
    </div>
  );
}

function confirmRollback(fn: () => void) {
  if (window.confirm("Roll back this import? Inserted records are removed and updated records are restored to their previous values.")) fn();
}

function SampleRecords({ rows }: { rows?: any[] }) {
  if (!rows?.length) return null;
  const cols = Object.keys(rows[0]).filter((c) => !c.startsWith("_") && rows.some((r) => r[c] != null)).slice(0, 14);
  return (
    <ChartCard title="Standardised sample" description="First records after mapping, cleaning and normalisation">
      <div className="overflow-auto rounded-md border"><table className="w-full text-xs">
        <thead className="bg-muted"><tr>{cols.map((c) => <th key={c} className="whitespace-nowrap px-2 py-1.5 text-left font-medium">{c}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i} className="border-t">{cols.map((c) => <td key={c} className="whitespace-nowrap px-2 py-1.5">{r[c] == null ? "—" : String(r[c])}</td>)}</tr>)}</tbody>
      </table></div>
    </ChartCard>
  );
}

function ErrorList({ imp }: { imp: any }) {
  if (!imp.errors?.length) return null;
  return (
    <ChartCard title="Validation report" description="Every rejected, skipped or flagged row with its reason"
      actions={<Button size="sm" variant="outline" onClick={() => download(`/api/imports/${imp.id}/errors.csv`).catch((e) => toast.error(e.message))}><Download /> CSV</Button>}>
      <div className="max-h-80 overflow-auto rounded-md border"><table className="w-full text-xs">
        <thead className="sticky top-0 bg-muted"><tr><th className="px-2 py-1.5 text-left">Row</th><th className="px-2 text-left">Worksheet</th><th className="px-2 text-left">Column</th><th className="px-2 text-left">Type</th><th className="px-2 text-left">Reason</th><th className="px-2 text-left">Value</th></tr></thead>
        <tbody>{imp.errors.map((e: any, i: number) => (
          <tr key={i} className="border-t"><td className="num px-2 py-1.5">{e.row_number ?? "—"}</td><td className="px-2">{e.sheet_name ?? "—"}</td><td className="px-2">{e.column ?? "—"}</td>
            <td className="px-2"><Badge variant={e.severity === "error" ? "danger" : e.severity === "warning" ? "warning" : "muted"}>{e.severity}</Badge></td>
            <td className="px-2">{e.reason}</td><td className="max-w-48 truncate px-2 text-muted-foreground">{e.raw_value ?? ""}</td></tr>
        ))}</tbody>
      </table></div>
    </ChartCard>
  );
}

function MappingDialog({ imp, onClose, onDone }: { imp: any; onClose: () => void; onDone: () => void }) {
  const { data: meta } = useApi<any>("/api/mapping/fields");
  const { data: raw } = useApi<any>(`/api/imports/${imp.id}/raw?rows=30`);
  const [headerRow, setHeaderRow] = useState<number>(imp.preview?.header_row ?? 0);
  const [platform, setPlatform] = useState(imp.source_platform ?? "");
  const [dataset, setDataset] = useState(imp.dataset ?? "ad_performance");
  const [granularity, setGranularity] = useState(imp.granularity ?? "");
  const [dateMode, setDateMode] = useState("daily");
  const [dayfirst, setDayfirst] = useState(true);
  const [name, setName] = useState(imp.file_name.replace(/\.[^.]+$/, ""));
  const [cols, setCols] = useState<Record<string, string>>({});
  const [keys, setKeys] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const headers: string[] = useMemo(() => (raw?.rows?.[headerRow] ?? []).map((h: any) => (h == null ? "" : String(h).trim())).filter(Boolean), [raw, headerRow]);
  const ds = meta?.datasets?.[dataset];
  const save = async () => {
    setBusy(true);
    try {
      await post(`/api/imports/${imp.id}/mapping`, { name, source_platform: platform, dataset, granularity: granularity || ds.granularities[0].key, header_row: headerRow,
        columns: Object.fromEntries(Object.entries(cols).filter(([, v]) => v)), key_fields: keys, date_mode: dateMode, dayfirst, save_as_template: true });
      toast.success("Mapping saved as a reusable template");
      onDone();
    } catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  };
  return (
    <Dialog open onClose={onClose} title="Map report columns" wide>
      {!meta || !raw ? <p className="text-sm">Loading…</p> : (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-3">
            <div><Label>Template name</Label><Input value={name} onChange={(e) => setName(e.target.value)} /></div>
            <div><Label>Source platform</Label><Select className="w-full" value={platform} onChange={(e) => setPlatform(e.target.value)}>
              <option value="">Choose…</option>{meta.source_platforms.map((s: any) => <option key={s.key} value={s.key}>{s.label}</option>)}</Select></div>
            <div><Label>Data type</Label><Select className="w-full" value={dataset} onChange={(e) => { setDataset(e.target.value); setCols({}); setKeys([]); setGranularity(""); }}>
              {Object.entries(meta.datasets).map(([k, v]: any) => <option key={k} value={k}>{v.label}</option>)}</Select></div>
            <div><Label>Reporting level</Label><Select className="w-full" value={granularity} onChange={(e) => setGranularity(e.target.value)}>
              {ds?.granularities.map((g: any) => <option key={g.key} value={g.key}>{g.label}</option>)}</Select></div>
            <div><Label>Dates</Label><Select className="w-full" value={dateMode} onChange={(e) => setDateMode(e.target.value)}>
              <option value="daily">One date per row</option><option value="range">Whole report covers a period</option><option value="snapshot">Snapshot (inventory)</option></Select></div>
            <div><Label>Header row</Label><Select className="w-full" value={headerRow} onChange={(e) => setHeaderRow(Number(e.target.value))}>
              {raw.rows.slice(0, 30).map((r: any[], i: number) => <option key={i} value={i}>Row {i + 1}: {r.filter(Boolean).slice(0, 4).join(" | ").slice(0, 60)}</option>)}</Select></div>
          </div>
          <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={dayfirst} onChange={(e) => setDayfirst(e.target.checked)} /> Dates are day-first (DD/MM/YYYY)</label>
          <div className="max-h-[40vh] overflow-auto rounded-md border">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-muted"><tr><th className="px-2 py-1.5 text-left">Standard field</th><th className="px-2 text-left">Column in this file</th><th className="px-2 text-left">Part of unique key</th></tr></thead>
              <tbody>{ds && Object.entries(ds.fields).map(([f, spec]: any) => (
                <tr key={f} className="border-t">
                  <td className="px-2 py-1">{spec.label} <span className="text-muted-foreground">({spec.type})</span></td>
                  <td className="px-2"><Select className="h-7 w-full text-xs" value={cols[f] ?? ""} onChange={(e) => setCols({ ...cols, [f]: e.target.value })}>
                    <option value="">— not in file —</option>{headers.map((h) => <option key={h} value={h}>{h}</option>)}</Select></td>
                  <td className="px-2 text-center">{spec.type === "str" && <input type="checkbox" aria-label={`Use ${f} in key`} checked={keys.includes(f)} disabled={!cols[f]} onChange={(e) => setKeys(e.target.checked ? [...keys, f] : keys.filter((k) => k !== f))} />}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <p className="text-[11px] text-muted-foreground">The unique key (plus the date / period) decides when a later upload updates a row instead of adding a new one — e.g. campaign ID for a campaign report, order ID + SKU for order lines.</p>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={onClose}>Cancel</Button>
            <Button onClick={save} disabled={busy || !platform || !name || Object.values(cols).filter(Boolean).length < 2}>Save template and preview</Button>
          </div>
        </div>
      )}
    </Dialog>
  );
}
