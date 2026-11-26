"use client";
import { X } from "lucide-react";
import * as React from "react";
import { Input, Select } from "@/components/ui/input";
import { useApi } from "@/lib/api";
import { PERIODS, useFilters } from "@/lib/filters";
import { cn } from "@/lib/utils";

type Options = { channels: { key: string; label: string }[]; ad_platforms: { key: string; label: string }[]; categories: string[]; products: { id: number; name: string }[] };

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick} aria-pressed={active}
      className={cn("rounded-full border px-2.5 py-1 text-xs transition-colors", active ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:bg-accent")}>
      {children}
    </button>
  );
}

/** Global filters — one row above all charts, persisted in the URL. */
export function FilterBar({ mode = "sales" }: { mode?: "sales" | "ads" }) {
  const f = useFilters();
  const { data } = useApi<Options>("/api/analytics/filters");
  const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  return (
    <div className="z-10 flex flex-wrap md:sticky md:top-14 items-center gap-2 border-b bg-background/95 px-4 py-2 backdrop-blur md:px-6">
      <Select aria-label="Reporting period" value={f.period} onChange={(e) => f.set({ period: e.target.value })} className="h-8 text-xs">
        {PERIODS.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
      </Select>
      {f.period === "custom" && (
        <div className="flex items-center gap-1">
          <Input type="date" aria-label="Start date" value={f.start ?? ""} onChange={(e) => f.set({ start: e.target.value })} className="h-8 w-36 text-xs" />
          <span className="text-xs text-muted-foreground">to</span>
          <Input type="date" aria-label="End date" value={f.end ?? ""} onChange={(e) => f.set({ end: e.target.value })} className="h-8 w-36 text-xs" />
        </div>
      )}
      <Select aria-label="Comparison" value={f.compare} onChange={(e) => f.set({ compare: e.target.value })} className="h-8 text-xs">
        <option value="previous_period">vs previous period</option>
        <option value="previous_month">vs same days last month</option>
        <option value="previous_year">vs same period last year</option>
      </Select>
      <div className="mx-1 hidden h-5 w-px bg-border md:block" />
      <div className="flex flex-wrap gap-1">
        {mode === "ads"
          ? data?.ad_platforms.map((c) => <Chip key={c.key} active={f.adPlatforms.includes(c.key)} onClick={() => f.set({ adPlatforms: toggle(f.adPlatforms, c.key) })}>{c.label}</Chip>)
          : data?.channels.map((c) => <Chip key={c.key} active={f.channels.includes(c.key)} onClick={() => f.set({ channels: toggle(f.channels, c.key) })}>{c.label}</Chip>)}
      </div>
      {!!data?.categories.length && (
        <Select aria-label="Category" value={f.categories[0] ?? ""} onChange={(e) => f.set({ categories: e.target.value ? [e.target.value] : [] })} className="h-8 text-xs">
          <option value="">All categories</option>
          {data.categories.map((c) => <option key={c}>{c}</option>)}
        </Select>
      )}
      {!!data?.products.length && (
        <Select aria-label="Product" value={f.products[0] ?? ""} onChange={(e) => f.set({ products: e.target.value ? [e.target.value] : [] })} className="h-8 max-w-48 text-xs">
          <option value="">All products</option>
          {data.products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </Select>
      )}
      {(f.channels.length > 0 || f.adPlatforms.length > 0 || f.categories.length > 0 || f.products.length > 0) && (
        <button onClick={() => f.set({ channels: [], adPlatforms: [], categories: [], products: [] })} className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
          <X className="size-3" /> Clear
        </button>
      )}
    </div>
  );
}
