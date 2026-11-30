"use client";
import { CalendarDays, Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { DataTable } from "@/components/data";
import { MonthPicker, PRESETS, presetRange } from "@/components/period";
import { useCan } from "@/components/shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/input";
import { Dialog, EmptyState } from "@/components/ui/misc";
import { del, post, put, useApi } from "@/lib/api";
import { cn, fmt, fmtDate } from "@/lib/utils";

const today = () => new Date().toISOString().slice(0, 10);
const num = (v: any) => (v === "" || v == null ? null : Number(v));
const STATUS_LABEL: Record<string, string> = { planned: "Planned", done: "Done", cancelled: "Cancelled" };

function Stat({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "bad" | "good" }) {
  return (
    <Card><CardContent className="p-4">
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      <p className={cn("num mt-1 text-2xl font-semibold tracking-tight", tone === "bad" && "text-destructive", tone === "good" && "text-emerald-600 dark:text-emerald-400")}>{value}</p>
      {sub && <p className="mt-1 text-xs text-muted-foreground">{sub}</p>}
    </CardContent></Card>
  );
}

export default function EventsPage() {
  const can = useCan();
  const [preset, setPreset] = useState("last_6");
  const [custom, setCustom] = useState<[string, string]>(presetRange("last_6"));
  const [from, to] = preset === "custom" ? custom : presetRange(preset);
  useEffect(() => { try { const p = localStorage.getItem("pf.events.preset"); if (p) setPreset(p); } catch { /* ignore */ } }, []);
  const choosePreset = (p: string) => { if (p === "custom") setCustom([from, to]); setPreset(p); try { localStorage.setItem("pf.events.preset", p); } catch { /* ignore */ } };
  const range = preset === "all" ? "" : `?from_month=${from}&to_month=${to}`;
  const { data, mutate } = useApi<any>(`/api/events${range}`);
  const { data: ads } = useApi<any>(preset === "all" ? null : `/api/ad-spend?from_month=${from}&to_month=${to}`);
  const [evEdit, setEvEdit] = useState<any | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);
  const t = data?.totals ?? {};
  const opts = data?.options ?? { event_types: [], categories: [], statuses: [], payment_modes: [] };
  const adSpendInclGst = ads?.totals?.spend_incl_gst ?? null;

  const saveEvent = async () => {
    const body = { ...evEdit, end_date: evEdit.end_date || null, sales_amount: num(evEdit.sales_amount), orders: num(evEdit.orders),
      city: evEdit.city || null, venue: evEdit.venue || null, event_type: evEdit.event_type || null, notes: evEdit.notes || null };
    try {
      const r: any = evEdit.id ? await put(`/api/events/${evEdit.id}`, body) : await post("/api/events", body);
      toast.success(evEdit.id ? "Event updated" : "Event added — now add its charges");
      setEvEdit(null); mutate();
      if (!evEdit.id) setOpenId(r.id);
    } catch (e: any) { toast.error(e.message); }
  };
  const removeEvent = async (e: any) => {
    if (!confirm(`Delete "${e.name}" and all ${e.expense_count} of its charges?`)) return;
    try { await del(`/api/events/${e.id}`); toast.success("Event deleted"); mutate(); } catch (err: any) { toast.error(err.message); }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-3">
        <div><Label>Period</Label>
          <Select aria-label="Period" value={preset} onChange={(e) => choosePreset(e.target.value)} className="w-60">
            {PRESETS.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}</Select></div>
        {preset === "custom" && <>
          <MonthPicker label="From" value={custom[0]} onChange={(v) => setCustom([v, custom[1]])} />
          <MonthPicker label="To" value={custom[1]} onChange={(v) => setCustom([custom[0], v])} />
        </>}
        <div className="ml-auto">
          {can("manage_events") && <Button onClick={() => setEvEdit({ name: "", start_date: today(), end_date: "", city: "", venue: "", event_type: "", status: "done", sales_amount: "", orders: "", notes: "" })}><Plus /> Add event</Button>}
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Event charges" value={fmt(t.cost, "inr")} sub={`${t.events ?? 0} event${t.events === 1 ? "" : "s"}${t.paid_personally ? ` · ${fmt(t.paid_personally, "inr")} paid personally` : ""}`} />
        <Stat label="Sales at events" value={fmt(t.sales, "inr")} sub={t.orders != null ? `${fmt(t.orders)} orders` : "Enter sales on each event"} />
        <Stat label="Net (sales − charges)" value={fmt(t.net, "inr")} tone={t.net == null ? undefined : t.net < 0 ? "bad" : "good"} sub="Events with sales entered" />
        <Stat label="Total marketing spend" value={preset === "all" ? "—" : fmt((adSpendInclGst ?? 0) + (t.cost ?? 0) || null, "inr")}
          sub={preset === "all" ? "Choose a period to combine with ads" : `Ads ${fmt(adSpendInclGst, "inr")} (incl. GST) + events ${fmt(t.cost, "inr")}`} />
      </div>

      <Card>
        <CardHeader><CardTitle>Events</CardTitle></CardHeader>
        <CardContent>
          {data && data.items.length === 0 ? (
            <EmptyState icon={<CalendarDays />} title="No events in this period">Add an event, then add each charge (stall fee, travel, stay…) to it.</EmptyState>
          ) : (
            <DataTable rows={data?.items} loading={!data} rowKey={(r) => String(r.id)} initialSort={{ key: "start_date", dir: "desc" }} columns={[
              { key: "start_date", label: "Date", value: (r) => r.start_date, render: (r) => <span className="whitespace-nowrap">{fmtDate(r.start_date)}{r.end_date && r.end_date !== r.start_date ? ` – ${fmtDate(r.end_date)}` : ""}</span> },
              { key: "name", label: "Event", render: (r) => <div><button className="text-left font-medium underline-offset-2 hover:underline" onClick={() => setOpenId(r.id)}>{r.name}</button>{r.event_type && <p className="text-xs text-muted-foreground">{r.event_type}</p>}</div> },
              { key: "city", label: "City" },
              { key: "status", label: "Status", render: (r) => <Badge variant={r.status === "done" ? "default" : "muted"}>{STATUS_LABEL[r.status] ?? r.status}</Badge> },
              { key: "cost", label: "Charges", unit: "inr" }, { key: "sales_amount", label: "Sales", unit: "inr" },
              { key: "net", label: "Net", value: (r) => r.net, render: (r) => <span className={cn(r.net != null && r.net < 0 && "text-destructive")}>{fmt(r.net, "inr")}</span>, align: "right" },
              { key: "actions", label: "", render: (r) => (
                <div className="flex justify-end gap-1">
                  <Button size="sm" variant="outline" onClick={() => setOpenId(r.id)}>Charges ({r.expense_count})</Button>
                  {can("manage_events") && <>
                    <Button size="sm" variant="ghost" aria-label="Edit event" onClick={() => setEvEdit({ ...r, end_date: r.end_date ?? "", sales_amount: r.sales_amount ?? "", orders: r.orders ?? "" })}><Pencil /></Button>
                    <Button size="sm" variant="ghost" aria-label="Delete event" onClick={() => removeEvent(r)}><Trash2 /></Button>
                  </>}
                </div>) },
            ]} />
          )}
        </CardContent>
      </Card>

      {data?.by_category?.length > 0 && (
        <Card>
          <CardHeader><CardTitle>Charges by category</CardTitle></CardHeader>
          <CardContent>
            <DataTable search={false} rows={data.by_category} rowKey={(r) => r.category} columns={[
              { key: "category", label: "Category" }, { key: "amount", label: "Amount (incl. GST)", unit: "inr" },
              { key: "share", label: "Share", value: (r) => (t.cost ? r.amount / t.cost : null), render: (r) => (t.cost ? `${Math.round((r.amount / t.cost) * 100)}%` : "—"), align: "right" },
            ]} />
          </CardContent>
        </Card>
      )}
      <p className="text-xs text-muted-foreground">{data?.notes?.join(" ")}</p>

      <Dialog open={!!evEdit} onClose={() => setEvEdit(null)} title={evEdit?.id ? "Edit event" : "Add event"} wide>
        {evEdit && (
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <div className="col-span-2"><Label>Event name</Label><Input value={evEdit.name} onChange={(e) => setEvEdit({ ...evEdit, name: e.target.value })} placeholder="e.g. Mumbai Food Fest 2026" /></div>
              <div><Label>Start date</Label><Input type="date" value={evEdit.start_date} onChange={(e) => setEvEdit({ ...evEdit, start_date: e.target.value })} /></div>
              <div><Label>End date (if more than one day)</Label><Input type="date" value={evEdit.end_date ?? ""} onChange={(e) => setEvEdit({ ...evEdit, end_date: e.target.value })} /></div>
              <div><Label>City</Label><Input value={evEdit.city ?? ""} onChange={(e) => setEvEdit({ ...evEdit, city: e.target.value })} /></div>
              <div><Label>Venue / organiser</Label><Input value={evEdit.venue ?? ""} onChange={(e) => setEvEdit({ ...evEdit, venue: e.target.value })} /></div>
              <div><Label>Type</Label><Select className="w-full" value={evEdit.event_type ?? ""} onChange={(e) => setEvEdit({ ...evEdit, event_type: e.target.value })}>
                <option value="">—</option>{opts.event_types.map((x: string) => <option key={x}>{x}</option>)}</Select></div>
              <div><Label>Status</Label><Select className="w-full" value={evEdit.status} onChange={(e) => setEvEdit({ ...evEdit, status: e.target.value })}>
                {opts.statuses.map((x: string) => <option key={x} value={x}>{STATUS_LABEL[x] ?? x}</option>)}</Select></div>
              <div><Label>Sales at the event (₹, optional)</Label><Input type="number" min="0" step="any" value={evEdit.sales_amount ?? ""} onChange={(e) => setEvEdit({ ...evEdit, sales_amount: e.target.value })} /></div>
              <div><Label>Orders / bills (optional)</Label><Input type="number" min="0" step="1" value={evEdit.orders ?? ""} onChange={(e) => setEvEdit({ ...evEdit, orders: e.target.value })} /></div>
              <div className="col-span-2"><Label>Notes</Label><Input value={evEdit.notes ?? ""} onChange={(e) => setEvEdit({ ...evEdit, notes: e.target.value })} /></div>
            </div>
            <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setEvEdit(null)}>Cancel</Button>
              <Button onClick={saveEvent} disabled={!evEdit.name?.trim() || !evEdit.start_date}>Save</Button></div>
          </div>
        )}
      </Dialog>

      {openId != null && <EventCharges id={openId} options={opts} canEdit={can("manage_events")} onClose={() => setOpenId(null)} onChange={() => mutate()} />}
    </div>
  );
}

function EventCharges({ id, options, canEdit, onClose, onChange }: { id: number; options: any; canEdit: boolean; onClose: () => void; onChange: () => void }) {
  const { data, mutate } = useApi<any>(`/api/events/${id}`);
  const blank = () => ({ expense_date: data?.start_date ?? today(), category: options.categories[0] ?? "Other", description: "", amount: "", gst_amount: "", payment_mode: "", paid_by: "Company", reference: "", notes: "" });
  const [x, setX] = useState<any | null>(null);
  const refresh = () => { mutate(); onChange(); };
  const save = async () => {
    const body = { ...x, expense_date: x.expense_date || null, amount: Number(x.amount), gst_amount: num(x.gst_amount),
      description: x.description || null, payment_mode: x.payment_mode || null, paid_by: (x.paid_by || "Company").trim(), reference: x.reference || null, notes: x.notes || null };
    try {
      x.id ? await put(`/api/event-expenses/${x.id}`, body) : await post(`/api/events/${id}/expenses`, body);
      toast.success("Charge saved"); setX(null); refresh();
    } catch (e: any) { toast.error(e.message); }
  };
  const remove = async (r: any) => {
    if (!confirm(`Delete this ${r.category} charge of ${fmt(r.amount, "inr2")}?`)) return;
    try { await del(`/api/event-expenses/${r.id}`); refresh(); } catch (e: any) { toast.error(e.message); }
  };
  return (
    <Dialog open onClose={onClose} title={data ? `${data.name} — charges` : "Charges"} wide>
      {!data ? <p className="text-sm text-muted-foreground">Loading…</p> : (
        <div className="space-y-4">
          <div className="grid gap-2 text-sm sm:grid-cols-4">
            <div><p className="text-xs text-muted-foreground">Charges</p><p className="num font-semibold">{fmt(data.cost, "inr2")}</p></div>
            <div><p className="text-xs text-muted-foreground">Sales</p><p className="num font-semibold">{fmt(data.sales_amount, "inr2")}</p></div>
            <div><p className="text-xs text-muted-foreground">Net</p><p className={cn("num font-semibold", data.net != null && data.net < 0 && "text-destructive")}>{fmt(data.net, "inr2")}</p></div>
            <div><p className="text-xs text-muted-foreground">Paid personally</p><p className="num font-semibold">{fmt(data.paid_personally, "inr2")}</p></div>
          </div>
          {x ? (
            <div className="space-y-3 rounded-md border p-3">
              <div className="grid grid-cols-2 gap-3">
                <div><Label>Date</Label><Input type="date" value={x.expense_date ?? ""} onChange={(e) => setX({ ...x, expense_date: e.target.value })} /></div>
                <div><Label>Category</Label><Select className="w-full" value={x.category} onChange={(e) => setX({ ...x, category: e.target.value })}>
                  {options.categories.map((c: string) => <option key={c}>{c}</option>)}</Select></div>
                <div className="col-span-2"><Label>Description</Label><Input value={x.description ?? ""} onChange={(e) => setX({ ...x, description: e.target.value })} placeholder="e.g. 3×3 m stall, 2 days" /></div>
                <div><Label>Amount paid (₹, incl. GST)</Label><Input type="number" min="0" step="any" value={x.amount} onChange={(e) => setX({ ...x, amount: e.target.value })} /></div>
                <div><Label>GST included (₹, optional)</Label><Input type="number" min="0" step="any" value={x.gst_amount ?? ""} onChange={(e) => setX({ ...x, gst_amount: e.target.value })} /></div>
                <div><Label>Payment mode</Label><Select className="w-full" value={x.payment_mode ?? ""} onChange={(e) => setX({ ...x, payment_mode: e.target.value })}>
                  <option value="">—</option>{options.payment_modes.map((m: string) => <option key={m}>{m}</option>)}</Select></div>
                <div><Label>Paid by</Label><Input value={x.paid_by ?? ""} onChange={(e) => setX({ ...x, paid_by: e.target.value })} placeholder="Company, or the person's name" /></div>
                <div><Label>Bill / reference no.</Label><Input value={x.reference ?? ""} onChange={(e) => setX({ ...x, reference: e.target.value })} /></div>
                <div><Label>Notes</Label><Input value={x.notes ?? ""} onChange={(e) => setX({ ...x, notes: e.target.value })} /></div>
              </div>
              <p className="text-xs text-muted-foreground">If someone paid from their own pocket, put their name in <b>Paid by</b> — that is what reimbursements will use.</p>
              <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setX(null)}>Cancel</Button>
                <Button onClick={save} disabled={!x.amount || Number(x.amount) <= 0 || !x.category}>Save charge</Button></div>
            </div>
          ) : canEdit && <Button onClick={() => setX(blank())}><Plus /> Add charge</Button>}
          <DataTable search={false} rows={data.expenses} rowKey={(r) => String(r.id)} empty="No charges yet." columns={[
            { key: "expense_date", label: "Date", value: (r) => r.expense_date, render: (r) => fmtDate(r.expense_date) },
            { key: "category", label: "Category" }, { key: "description", label: "Description" },
            { key: "amount", label: "Amount", unit: "inr2" }, { key: "gst_amount", label: "GST", unit: "inr2" },
            { key: "payment_mode", label: "Mode" }, { key: "paid_by", label: "Paid by" },
            ...(canEdit ? [{ key: "actions", label: "", render: (r: any) => (
              <div className="flex justify-end gap-1">
                <Button size="sm" variant="ghost" aria-label="Edit charge" onClick={() => setX({ ...r, gst_amount: r.gst_amount ?? "" })}><Pencil /></Button>
                <Button size="sm" variant="ghost" aria-label="Delete charge" onClick={() => remove(r)}><Trash2 /></Button>
              </div>) }] : []),
          ]} />
        </div>
      )}
    </Dialog>
  );
}
