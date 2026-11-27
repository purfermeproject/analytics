"use client";
import { useState } from "react";
import { toast } from "sonner";
import { PageIntro, useCan } from "@/components/shell";
import { Button } from "@/components/ui/button";
import { ImportTable } from "@/components/views/import-table";
import { Select } from "@/components/ui/input";
import { Notice } from "@/components/ui/misc";
import { post, useApi } from "@/lib/api";

const STATUSES = [["", "All statuses"], ["committed,partial", "Imported"], ["ready,needs_review", "Awaiting approval"], ["needs_mapping,needs_period", "Needs action"],
  ["failed,unreadable", "Failed"], ["rejected,rolled_back,duplicate_file", "Rejected / rolled back / duplicate"]];

export default function ImportsPage() {
  const [status, setStatus] = useState("");
  const { data, isLoading, error, mutate } = useApi<any>(`/api/imports?limit=500${status ? `&status=${status}` : ""}`, { refreshInterval: 15000 });
  const can = useCan();
  const [busy, setBusy] = useState(false);
  const ready = (data?.items ?? []).filter((i: any) => i.status === "ready" && !i.error_count);
  const importAll = async () => {
    setBusy(true);
    try {
      const r: any = await post("/api/imports/commit-batch", { ids: ready.map((i: any) => i.id) });
      const ok = r.results.filter((x: any) => x.status === "committed" || x.status === "partial").length;
      const failed = r.results.filter((x: any) => x.status === "error");
      toast.success(`${ok} report(s) imported — open Executive Overview or Advertising Analytics to see them`);
      if (failed.length) toast.error(`${failed.length} could not be imported: ${failed[0].error}`);
      mutate();
    } catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  };
  const reprocess = async () => {
    if (!confirm("Re-read reports with the latest rules? Imported reports are updated (nothing is duplicated) and unrecognised reports are checked again.")) return;
    setBusy(true);
    try {
      const r: any = await post("/api/imports/reprocess", {});
      const ok = r.results.filter((x: any) => x.status !== "error");
      const changed = ok.reduce((a: number, x: any) => a + (x.updated || 0) + (x.inserted || 0), 0);
      const recognised = ok.filter((x: any) => x.recognised_as && x.status !== "needs_mapping").length;
      toast.success(`${ok.length} report(s) re-processed · ${changed} row(s) updated${recognised ? ` · ${recognised} newly recognised — click “Import all ready reports”` : ""}`);
      const bad = r.results.filter((x: any) => x.status === "error");
      if (bad.length) toast.error(`${bad.length} could not be re-processed: ${bad[0].file} — ${bad[0].error}`);
      mutate();
    } catch (e: any) { toast.error(e.message); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-4">
      <PageIntro actions={<>{can("commit_import") && <Button variant="outline" disabled={busy} onClick={reprocess}>Re-process imported reports</Button>}<Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status filter">{STATUSES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></>}>
        Every report ever uploaded, with its checksum, detected period, record counts and outcome. Open a row to review, approve, map, reject or roll back.
      </PageIntro>
      {error && <Notice tone="danger">{error.message}</Notice>}
      {ready.length > 0 && can("commit_import") && (
        <Notice><div className="flex flex-wrap items-center gap-3">
          <span>{ready.length} report(s) passed validation and are waiting for approval. Data appears in the dashboards only after import.</span>
          <Button size="sm" disabled={busy} onClick={importAll}>Import all ready reports</Button>
        </div></Notice>
      )}
      <ImportTable loading={isLoading} rows={data?.items} onChanged={() => mutate()} />
    </div>
  );
}
