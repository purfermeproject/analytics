"use client";
import Link from "next/link";
import { DataTable } from "@/components/data";
import { Status } from "@/components/views/common";
import { Badge } from "@/components/ui/badge";
import { fmtDate, fmtDateTime } from "@/lib/utils";

export function ImportTable({ rows, loading, compact }: { rows?: any[]; loading?: boolean; compact?: boolean }) {
  return (
    <DataTable loading={loading} rows={rows} search={!compact} rowKey={(r) => r.id} columns={[
      { key: "archive_path", label: "File", render: (r) => (
        <Link href={`/imports/${r.id}`} className="font-medium hover:underline">{r.archive_path.split("/").slice(-1)[0]}{r.sheet_name ? ` [${r.sheet_name}]` : ""}</Link>) },
      { key: "status", label: "Status", render: (r) => <Status status={r.status} /> },
      { key: "source_platform", label: "Platform" },
      { key: "template_name", label: "Report type", render: (r) => r.template_name ? (
        <span className="flex items-center gap-1">{r.template_name}{r.verification === "unverified" && <Badge variant="warning" title="Template not yet validated against an original platform file">unverified</Badge>}</span>) : "—" },
      { key: "report_start", label: "Period", render: (r) => r.report_start ? `${fmtDate(r.report_start)} – ${fmtDate(r.report_end)}` : "—" },
      { key: "total_records", label: "Rows", unit: "num" },
      { key: "new_records", label: "New / updated", value: (r) => r.inserted_records || r.new_records,
        render: (r) => r.status === "committed" || r.status === "partial" ? `${r.inserted_records} / ${r.updated_records}` : r.new_records != null ? `${r.new_records} / ${r.updated_preview}` : "—" },
      { key: "failed_records", label: "Errors", render: (r) => (r.failed_records || r.error_count) ? <Badge variant="danger">{r.failed_records || r.error_count}</Badge> : "0" },
      ...(compact ? [] : [{ key: "uploaded_at", label: "Uploaded", render: (r: any) => fmtDateTime(r.uploaded_at) }, { key: "uploaded_by", label: "By" }]),
    ]} />
  );
}
