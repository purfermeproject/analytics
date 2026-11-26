"use client";
import { Plus, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { DataTable } from "@/components/data";
import { PageIntro, useCan } from "@/components/shell";
import { ChartCard } from "@/components/views/common";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Label, Select } from "@/components/ui/input";
import { Dialog } from "@/components/ui/misc";
import { post, put, useApi } from "@/lib/api";

const EMPTY = { internal_sku: "", name: "", category: "", weight_grams: "", pack_size: "", mrp: "", cogs: "", gst_rate: "", status: "active", identifiers: [] as any[], components: [] as any[] };
const CATS = ["Cookies", "Peanut Butter", "Porridge", "Protein Bars", "Combos", "Gift Boxes"];

export default function ProductMasterPage() {
  const can = useCan();
  const { data, mutate } = useApi<any>("/api/products");
  const { data: unmapped, mutate: mu } = useApi<any>("/api/products/unmapped");
  const [edit, setEdit] = useState<any | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const types = data?.identifier_types ?? {};

  const importCsv = async (f: File) => {
    const form = new FormData();
    form.append("file", f);
    try {
      const r: any = await post("/api/products/import", form);
      toast.success(`${r.created} created, ${r.updated} updated, ${r.relinked_records} records linked`);
      if (r.errors.length) toast.warning(`${r.errors.length} rows had problems: ${r.errors.slice(0, 3).map((e: any) => `row ${e.row}: ${e.reason}`).join("; ")}`);
      mutate(); mu();
    } catch (e: any) { toast.error(e.message); }
  };
  const save = async () => {
    const num = (v: any) => (v === "" || v == null ? null : Number(v));
    const body = { ...edit, category: edit.category || null, weight_grams: num(edit.weight_grams), pack_size: num(edit.pack_size), mrp: num(edit.mrp), cogs: num(edit.cogs), gst_rate: num(edit.gst_rate),
      identifiers: edit.identifiers.filter((i: any) => i.value), components: edit.components.filter((c: any) => c.component_id).map((c: any) => ({ component_id: Number(c.component_id), quantity: Number(c.quantity || 1) })) };
    try {
      const r: any = edit.id ? await put(`/api/products/${edit.id}`, body) : await post("/api/products", body);
      toast.success(`Saved${r.relinked_records ? ` · ${r.relinked_records} records linked` : ""}`);
      setEdit(null); mutate(); mu();
    } catch (e: any) { toast.error(e.message); }
  };

  return (
    <div className="space-y-6">
      <PageIntro actions={can("manage_products") && <>
        <Button variant="outline" onClick={() => file.current?.click()}><Upload /> Import CSV</Button>
        <input ref={file} type="file" accept=".csv" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) importCsv(f); }} />
        <Button onClick={() => setEdit({ ...EMPTY })}><Plus /> Add product</Button></>}>
        One internal product can carry many marketplace identifiers (ASIN, FSN, Shopify variant, Instamart item code…). Bundles list their components so component units are derived without double counting sales.
        CSV columns: internal_sku, name, category, weight_grams, pack_size, mrp, cogs, gst_rate, amazon_asin, amazon_seller_sku, flipkart_fsn, flipkart_sku, shopify_product_id, shopify_variant_id, shopify_sku, instamart_product_id, instamart_item_code (use | for several values).
      </PageIntro>
      <ChartCard title="Products">
        <DataTable rows={data?.items} rowKey={(r) => String(r.id)} columns={[
          { key: "name", label: "Product", render: (r) => <button className="text-left font-medium hover:underline" onClick={() => can("manage_products") && setEdit({ ...EMPTY, ...r, components: r.components.map((c: any) => ({ ...c })) })}>{r.name}</button> },
          { key: "internal_sku", label: "Internal SKU" }, { key: "category", label: "Category" },
          { key: "weight_grams", label: "Weight (g)", unit: "num" }, { key: "pack_size", label: "Pack", unit: "num" },
          { key: "mrp", label: "MRP", unit: "inr2" }, { key: "cogs", label: "COGS", unit: "inr2" }, { key: "gst_rate", label: "GST", unit: "pct" },
          { key: "identifiers", label: "Marketplace IDs", value: (r) => r.identifiers.map((i: any) => i.value).join(" "),
            render: (r) => <div className="flex flex-wrap gap-1">{r.identifiers.map((i: any) => <Badge key={i.id} variant="outline" title={types[i.id_type]?.label}>{i.value}</Badge>)}</div> },
          { key: "status", label: "Status", render: (r) => <span className="flex gap-1"><Badge variant={r.status === "active" ? "success" : "muted"}>{r.status}</Badge>{r.is_bundle && <Badge variant="secondary">bundle</Badge>}</span> },
        ]} empty="No products yet — add products or import a CSV." />
      </ChartCard>
      <ChartCard title="Unmapped identifiers in imported data" description="Add these to a product to include them in product analytics (past records are linked automatically)">
        <DataTable rows={unmapped?.items} search={false} columns={[
          { key: "ref", label: "Identifier" }, { key: "ref_type", label: "Type" }, { key: "channel", label: "Channel" }, { key: "name", label: "Name in report" }, { key: "records", label: "Records", unit: "num" },
        ]} empty="All imported identifiers are mapped." />
      </ChartCard>
      <Dialog open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? "Edit product" : "Add product"} wide>
        {edit && (
          <div className="space-y-4">
            <div className="grid gap-3 md:grid-cols-4">
              <div className="md:col-span-2"><Label>Name</Label><Input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></div>
              <div><Label>Internal SKU</Label><Input value={edit.internal_sku} onChange={(e) => setEdit({ ...edit, internal_sku: e.target.value })} /></div>
              <div><Label>Category</Label><Input list="cats" value={edit.category ?? ""} onChange={(e) => setEdit({ ...edit, category: e.target.value })} /><datalist id="cats">{CATS.map((c) => <option key={c} value={c} />)}</datalist></div>
              {(["weight_grams", "pack_size", "mrp", "cogs", "gst_rate"] as const).map((k) => (
                <div key={k}><Label>{{ weight_grams: "Weight (g)", pack_size: "Pack size", mrp: "MRP (₹)", cogs: "COGS per unit (₹)", gst_rate: "GST rate (%)" }[k]}</Label>
                  <Input type="number" step="any" value={edit[k] ?? ""} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} /></div>
              ))}
              <div><Label>Status</Label><Select className="w-full" value={edit.status} onChange={(e) => setEdit({ ...edit, status: e.target.value })}><option>active</option><option>inactive</option><option>archived</option></Select></div>
            </div>
            <div className="space-y-2">
              <Label>Marketplace identifiers</Label>
              {edit.identifiers.map((i: any, n: number) => (
                <div key={n} className="flex gap-2">
                  <Select value={i.id_type} onChange={(e) => { const ids = [...edit.identifiers]; ids[n] = { ...i, id_type: e.target.value }; setEdit({ ...edit, identifiers: ids }); }}>
                    {Object.entries(types).map(([k, v]: any) => <option key={k} value={k}>{v.label}</option>)}</Select>
                  <Input value={i.value} onChange={(e) => { const ids = [...edit.identifiers]; ids[n] = { ...i, value: e.target.value }; setEdit({ ...edit, identifiers: ids }); }} />
                  <Button variant="ghost" onClick={() => setEdit({ ...edit, identifiers: edit.identifiers.filter((_: any, j: number) => j !== n) })}>Remove</Button>
                </div>
              ))}
              <Button size="sm" variant="outline" onClick={() => setEdit({ ...edit, identifiers: [...edit.identifiers, { id_type: "amazon_asin", value: "" }] })}><Plus /> Identifier</Button>
            </div>
            <div className="space-y-2">
              <Label>Bundle components (leave empty for single products)</Label>
              {edit.components.map((c: any, n: number) => (
                <div key={n} className="flex gap-2">
                  <Select className="flex-1" value={c.component_id ?? ""} onChange={(e) => { const cs = [...edit.components]; cs[n] = { ...c, component_id: e.target.value }; setEdit({ ...edit, components: cs }); }}>
                    <option value="">Choose product…</option>{data?.items.filter((p: any) => p.id !== edit.id).map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select>
                  <Input type="number" className="w-24" value={c.quantity} onChange={(e) => { const cs = [...edit.components]; cs[n] = { ...c, quantity: e.target.value }; setEdit({ ...edit, components: cs }); }} />
                  <Button variant="ghost" onClick={() => setEdit({ ...edit, components: edit.components.filter((_: any, j: number) => j !== n) })}>Remove</Button>
                </div>
              ))}
              <Button size="sm" variant="outline" onClick={() => setEdit({ ...edit, components: [...edit.components, { component_id: "", quantity: 1 }] })}><Plus /> Component</Button>
            </div>
            <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save} disabled={!edit.name || !edit.internal_sku}>Save</Button></div>
          </div>
        )}
      </Dialog>
    </div>
  );
}
