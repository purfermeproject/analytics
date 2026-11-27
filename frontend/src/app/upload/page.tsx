"use client";
import { CloudUpload, FileArchive, Loader2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useRef, useState } from "react";
import { toast } from "sonner";
import { PageIntro } from "@/components/shell";
import { ImportTable } from "@/components/views/import-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Notice, Progress } from "@/components/ui/misc";
import { post, uploadWithProgress } from "@/lib/api";
import { cn } from "@/lib/utils";

type Item = { file: File; progress: number; state: "queued" | "uploading" | "processing" | "done" | "error"; result?: any; error?: string };
const ACCEPT = ".zip,.csv,.xlsx,.xls,.tsv,.txt";

export default function UploadPage() {
  const [items, setItems] = useState<Item[]>([]);
  const [drag, setDrag] = useState(false);
  const [autoCommit, setAutoCommit] = useState(false);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const update = (i: number, patch: Partial<Item>) => setItems((prev) => prev.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  const start = useCallback(async (files: File[]) => {
    const offset = items.length;
    setItems((prev) => [...prev, ...files.map((file) => ({ file, progress: 0, state: "queued" as const }))]);
    setBusy(true);
    await Promise.all(files.map(async (file, k) => {
      const i = offset + k;
      const form = new FormData();
      form.append("files", file);
      form.append("auto_commit", String(autoCommit));
      update(i, { state: "uploading" });
      try {
        const res = await uploadWithProgress("/api/uploads", form, (p) => update(i, { progress: p, state: p >= 100 ? "processing" : "uploading" }));
        update(i, { state: "done", progress: 100, result: res.uploads[0] });
      } catch (e: any) {
        update(i, { state: "error", error: e.message });
      }
    }));
    setBusy(false);
  }, [items.length, autoCommit]);

  const onDrop = (e: React.DragEvent) => { e.preventDefault(); setDrag(false); const f = Array.from(e.dataTransfer.files); if (f.length) start(f); };

  const ready = items.flatMap((it) => it.result?.imports ?? []).filter((i: any) => i.status === "ready");
  const commitReady = async () => {
    try {
      const r: any = await post("/api/imports/commit-batch", { ids: ready.map((i: any) => i.id) });
      const ok = r.results.filter((x: any) => x.status === "committed" || x.status === "partial").length;
      toast.success(`${ok} report(s) imported${r.sheets_sync_scheduled ? " · Google Sheets sync started" : ""}`);
      setItems((prev) => prev.map((it) => it.result ? { ...it, result: { ...it.result, imports: it.result.imports.map((imp: any) => {
        const res = r.results.find((x: any) => x.id === imp.id);
        return res ? { ...imp, status: res.status === "error" ? imp.status : res.status, inserted_records: res.inserted ?? 0, updated_records: res.updated ?? 0 } : imp;
      }) } } : it));
    } catch (e: any) { toast.error(e.message); }
  };

  return (
    <div className="space-y-6">
      <PageIntro>Upload original platform reports exactly as downloaded — ZIP archives (nested folders and multiple reports supported), CSV, XLS or XLSX. Reports are identified from their columns, sheet and file names; you review a preview before anything is written.</PageIntro>
      <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={onDrop}
        onClick={() => input.current?.click()} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && input.current?.click()}
        className={cn("flex cursor-pointer flex-col items-center justify-center gap-3 rounded-lg border-2 border-dashed bg-card px-6 py-14 text-center transition-colors",
          drag ? "border-primary bg-secondary/50" : "hover:border-primary/50")}>
        <CloudUpload className="size-10 text-muted-foreground" />
        <div><p className="font-medium">Drag and drop report files here</p><p className="text-xs text-muted-foreground">or click to choose · ZIP, CSV, XLS, XLSX · multiple files at once</p></div>
        <input ref={input} type="file" multiple accept={ACCEPT} className="hidden" onChange={(e) => { const f = Array.from(e.target.files ?? []); e.target.value = ""; if (f.length) start(f); }} />
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={autoCommit} onChange={(e) => setAutoCommit(e.target.checked)} className="size-4 accent-[hsl(var(--primary))]" />
        Import automatically when a report is recognised and has no validation errors
      </label>
      {ready.length > 0 && (
        <Notice><div className="flex flex-wrap items-center gap-3"><span>{ready.length} report(s) are validated and ready to import.</span>
          <Button size="sm" onClick={commitReady} disabled={busy}>Import all ready reports</Button></div></Notice>
      )}
      {items.map((it, i) => (
        <Card key={i}>
          <CardHeader className="flex-row items-center gap-3 space-y-0">
            <FileArchive className="size-5 text-muted-foreground" />
            <div className="min-w-0 flex-1">
              <CardTitle className="truncate">{it.file.name}</CardTitle>
              <p className="text-xs text-muted-foreground">{(it.file.size / 1024 / 1024).toFixed(2)} MB · {
                { queued: "Queued", uploading: `Uploading ${it.progress}%`, processing: "Extracting and identifying reports…", done: "Processed", error: "Failed" }[it.state]}</p>
            </div>
            {(it.state === "uploading" || it.state === "processing") && <Loader2 className="size-4 animate-spin" />}
          </CardHeader>
          <CardContent className="space-y-3">
            {it.state !== "done" && it.state !== "error" && <Progress value={it.progress} />}
            {it.error && <Notice tone="danger">{it.error}</Notice>}
            {it.result?.error && <Notice tone="danger">Upload rejected: {it.result.error}</Notice>}
            {it.result?.imports?.length > 0 && <ImportTable compact rows={it.result.imports} onChanged={(imp) => setItems((prev) => prev.map((x, j) => j !== i ? x : { ...x, result: { ...x.result, imports: x.result.imports.map((m: any) => (m.id === imp.id ? imp : m)) } }))} />}
            {it.result?.ignored?.length > 0 && (
              <details className="text-xs text-muted-foreground"><summary className="cursor-pointer">{it.result.ignored.length} file(s) not processed</summary>
                <ul className="mt-1 list-disc pl-5">{it.result.ignored.map((g: any, k: number) => <li key={k}>{g.path} — {g.reason}</li>)}</ul></details>
            )}
          </CardContent>
        </Card>
      ))}
      <p className="text-xs text-muted-foreground">Unrecognised reports can be mapped once in <Link href="/imports" className="underline">Import History</Link>; the mapping is saved as a template for future uploads.</p>
    </div>
  );
}
