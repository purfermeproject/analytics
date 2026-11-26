"use client";
import { useState } from "react";
import { toast } from "sonner";
import { DataTable } from "@/components/data";
import { PageIntro, useCan } from "@/components/shell";
import { ChartCard } from "@/components/views/common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, Notice } from "@/components/ui/misc";
import { put, useApi } from "@/lib/api";
import { fmtDateTime } from "@/lib/utils";

const V: Record<string, "success" | "warning" | "secondary"> = { verified: "success", unverified: "warning", user: "secondary" };

export default function DataMappingPage() {
  const can = useCan();
  const { data, mutate } = useApi<any>("/api/templates");
  const [view, setView] = useState<any | null>(null);
  const [json, setJson] = useState("");
  const update = async (t: any, body: any, msg: string) => {
    try { await put(`/api/templates/${t.id}`, body); toast.success(msg); mutate(); } catch (e: any) { toast.error(e.message); }
  };
  return (
    <div className="space-y-6">
      <PageIntro>Report templates define how each platform report is recognised and mapped to the standard data model. Built-in templates are <b>starter templates</b> based on documented column names and stay <i>unverified</i> until checked against an original report from your account. Templates you create through manual mapping are reused automatically.</PageIntro>
      <Notice tone="warning">Flipkart and Instamart templates are generic and only match when “Flipkart” / “Instamart” / “Swiggy” appears in the file or ZIP name. Upload an original sample of each report and adjust the mapping, then mark it verified.</Notice>
      <ChartCard title="Report templates">
        <DataTable rows={data?.items} rowKey={(r) => String(r.id)} columns={[
          { key: "name", label: "Template", render: (r) => <button className="text-left font-medium hover:underline" onClick={() => { setView(r); setJson(JSON.stringify(r.definition, null, 2)); }}>{r.name}</button> },
          { key: "source_platform", label: "Platform" }, { key: "dataset", label: "Data" }, { key: "granularity", label: "Level" },
          { key: "verification", label: "Status", render: (r) => <Badge variant={V[r.verification]}>{r.verification}</Badge> },
          { key: "is_active", label: "Active", render: (r) => (r.is_active ? "yes" : "no") },
          { key: "imports", label: "Imports", unit: "num" }, { key: "version", label: "Ver.", unit: "num" },
          { key: "updated_at", label: "Updated", render: (r) => fmtDateTime(r.updated_at) },
          { key: "actions", label: "", render: (r) => can("manage_mappings") && (
            <div className="flex gap-1">
              {r.verification !== "verified" && <Button size="sm" variant="outline" onClick={() => update(r, { verification: "verified" }, "Marked verified")}>Mark verified</Button>}
              <Button size="sm" variant="ghost" onClick={() => update(r, { is_active: !r.is_active }, r.is_active ? "Disabled" : "Enabled")}>{r.is_active ? "Disable" : "Enable"}</Button>
            </div>) },
        ]} />
      </ChartCard>
      <Dialog open={!!view} onClose={() => setView(null)} title={view?.name ?? ""} wide>
        {view && (
          <div className="space-y-3">
            <p className="text-xs text-muted-foreground">Column aliases are matched case- and punctuation-insensitively; entries starting with <code>re:</code> are regular expressions. See docs/MAPPING_ENGINE.md.</p>
            <textarea className="h-[50vh] w-full rounded-md border bg-muted/40 p-3 font-mono text-xs" value={json} onChange={(e) => setJson(e.target.value)} readOnly={!can("manage_mappings")} spellCheck={false} />
            {can("manage_mappings") && (
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setView(null)}>Close</Button>
                <Button onClick={() => { try { update(view, { definition: JSON.parse(json) }, "Template saved"); setView(null); } catch { toast.error("Invalid JSON"); } }}>Save changes</Button>
              </div>
            )}
          </div>
        )}
      </Dialog>
    </div>
  );
}
