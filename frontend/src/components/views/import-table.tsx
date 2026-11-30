"use client";
import Link from "next/link";
import { DataTable } from "@/components/data";
import { Status } from "@/components/views/common";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Select } from "@/components/ui/input";
import { post } from "@/lib/api";
import { fmtDate, fmtDateTime } from "@/lib/utils";

const pad = (n: number) => String(n).padStart(2, "0");
function monthOptions(): { value: string; label: string }[] {
  const out = [];
  const now = new Date();
  for (let i = 0; i < 24; i++) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    const end = new Date(d.getFullYear(), d.getMonth() + 1, 0);
    out.push({ value: `${d.getFullYear()}-${pad(d.getMonth() + 1)}-01|${end.getFullYear()}-${pad(end.getMonth() + 1)}-${pad(end.getDate())}`,
               label: d.toLocaleDateString("en-IN", { month: "long", year: "numeric" }) });
  }
  return out;
}

/** One-click month for reports that contain no dates (e.g. Amazon Campaign Manager export). */
function SetMonth({ id, onChanged }: { id: string; onChanged?: (imp: any) => void }) {
  return (
    <Select aria-label="Which month is this report?" className="h-7 text-xs" defaultValue=""
      onChange={async (e) => {
        if (!e.target.value) return;
        const [start, end] = e.target.value.split("|");
        try { const imp = await post(`/api/imports/${id}/period`, { start, end }); toast.success("Month set"); onChanged?.(imp); }
        catch (err: any) { toast.error(err.message); }
      }}>
      <option value="">Which month is this?</option>
      {monthOptions().map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </Select>
  );
}

export function ImportTable({ rows, loading, compact, onChanged }: { rows?: any[]; loading?: boolean; compact?: boolean; onChanged?: (imp: any) => void }) {
  return (
    <DataTable loading={loading} rows={rows} search={!compact} rowKey={(r) => r.id} columns={[
      { key: "archive_path", label: "File", render: (r) => (
        <Link href={`/imports/${r.id}`} className="font-medium hover:underline">{r.archive_path.split("/").slice(-1)[0]}{r.sheet_name ? ` [${r.sheet_name}]` : ""}</Link>) },
      { key: "status", label: "Status", render: (r) => r.status === "needs_period"
        ? <span className="flex items-center gap-2"><Status status={r.status} /><SetMonth id={r.id} onChanged={onChanged} /></span>
        : <Status status={r.status} /> },
      { key: "source_platform", label: "Platform" },
      { key: "template_name", label: "Report type", render: (r) => r.template_name ? (
        <span className="flex items-center gap-1">{r.template_name}{r.verification === "unverified" && <Badge variant="warning" title="Template not yet validated against an original platform file">unverified</Badge>}</span>) : "—" },
      { key: "report_start", label: "Period", render: (r) => r.report_start ? `${fmtDate(r.report_start)} – ${fmtDate(r.report_end)}` : "—" },
      { key: "total_records", label: "Rows", unit: "num" },
      { key: "new_records", label: "New / updated", value: (r) => r.inserted_records || r.new_records,
        render: (r) => r.note ? <span className="text-xs text-muted-foreground" title={r.note}>No activity — nothing to add</span>
          : r.status === "committed" || r.status === "partial" ? `${r.inserted_records} / ${r.updated_records}` : r.new_records != null ? `${r.new_records} / ${r.updated_preview}` : "—" },
      { key: "failed_records", label: "Errors", render: (r) => (r.failed_records || r.error_count) ? <Badge variant="danger">{r.failed_records || r.error_count}</Badge> : "0" },
      ...(compact ? [] : [{ key: "uploaded_at", label: "Uploaded", render: (r: any) => fmtDateTime(r.uploaded_at) }, { key: "uploaded_by", label: "By" }]),
    ]} />
  );
}
