"use client";
import { useState } from "react";
import { PageIntro } from "@/components/shell";
import { ImportTable } from "@/components/views/import-table";
import { Select } from "@/components/ui/input";
import { Notice } from "@/components/ui/misc";
import { useApi } from "@/lib/api";

const STATUSES = [["", "All statuses"], ["committed,partial", "Imported"], ["ready,needs_review", "Awaiting approval"], ["needs_mapping,needs_period", "Needs action"],
  ["failed,unreadable", "Failed"], ["rejected,rolled_back,duplicate_file", "Rejected / rolled back / duplicate"]];

export default function ImportsPage() {
  const [status, setStatus] = useState("");
  const { data, isLoading, error } = useApi<any>(`/api/imports?limit=500${status ? `&status=${status}` : ""}`, { refreshInterval: 15000 });
  return (
    <div className="space-y-4">
      <PageIntro actions={<Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status filter">{STATUSES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>}>
        Every report ever uploaded, with its checksum, detected period, record counts and outcome. Open a row to review, approve, map, reject or roll back.
      </PageIntro>
      {error && <Notice tone="danger">{error.message}</Notice>}
      <ImportTable loading={isLoading} rows={data?.items} />
    </div>
  );
}
