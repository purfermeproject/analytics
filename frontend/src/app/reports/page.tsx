"use client";
import { Download, FileSpreadsheet, FileText, RefreshCw, Sheet } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { useCan } from "@/components/shell";
import { ChartCard } from "@/components/views/common";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { download, post } from "@/lib/api";
import { useFilters } from "@/lib/filters";

const REPORTS = [
  ["platform", "Platform performance"], ["monthly", "Monthly business performance"], ["weekly", "Weekly performance"], ["daily", "Daily performance"],
  ["product", "Product performance"], ["campaign", "Campaign performance"], ["advertising", "Advertising performance"],
  ["profitability", "Profitability"], ["inventory", "Inventory"], ["import_history", "Import history"],
  ["master_advertising", "Standardised advertising data — all platforms, one format"], ["master_sales", "Standardised sales data — all platforms, one format"],
] as const;

export default function ReportsPage() {
  const f = useFilters();
  const can = useCan();
  const [busy, setBusy] = useState<string | null>(null);
  const lastMonth = (() => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1); return d.toISOString().slice(0, 7); })();
  const [month, setMonth] = useState(lastMonth);
  const run = async (id: string, fn: () => Promise<unknown>) => {
    setBusy(id);
    try { await fn(); } catch (e: any) { toast.error(e.message); } finally { setBusy(null); }
  };
  return (
    <div className="space-y-6">
      <ChartCard title="Consolidated monthly report" description="All platforms in one workbook / PDF summary">
        <div className="flex flex-wrap items-center gap-2">
          <Input type="month" value={month} onChange={(e) => setMonth(e.target.value)} className="w-44" aria-label="Month" />
          <Button disabled={!!busy} onClick={() => run("m-x", () => download(`/api/exports/monthly-consolidated?month=${month}&format=xlsx`))}><FileSpreadsheet /> Excel</Button>
          <Button variant="outline" disabled={!!busy} onClick={() => run("m-p", () => download(`/api/exports/monthly-consolidated?month=${month}&format=pdf`))}><FileText /> PDF summary</Button>
        </div>
      </ChartCard>
      <ChartCard title="Filtered reports" description="Uses the period and filters selected above">
        <div className="divide-y">
          {REPORTS.map(([key, label]) => (
            <div key={key} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span className="text-sm">{label}</span>
              <div className="flex gap-1">
                {(["xlsx", "csv", "pdf"] as const).map((fmt) => (
                  <Button key={fmt} size="sm" variant="outline" disabled={!!busy} onClick={() => run(`${key}-${fmt}`, () => download(`/api/exports/${key}?format=${fmt}&${f.query}`))}>
                    <Download /> {fmt.toUpperCase()}
                  </Button>
                ))}
              </div>
            </div>
          ))}
        </div>
      </ChartCard>
      <ChartCard title="Google Sheets" description="Pushes all 16 reporting tabs to the master spreadsheet (configure in Settings)">
        <Button disabled={!can("sheets_sync") || !!busy} onClick={() => run("sheets", async () => { await post("/api/sheets/sync"); toast.success("Google Sheets sync started — check Settings for status."); })}>
          {busy === "sheets" ? <RefreshCw className="animate-spin" /> : <Sheet />} Sync to Google Sheets now
        </Button>
      </ChartCard>
    </div>
  );
}
