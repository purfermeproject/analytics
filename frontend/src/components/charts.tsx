"use client";
/* Chart conventions: one y-axis per chart (never dual-axis); categorical colours in fixed
   order per entity; 2px lines; recessive grid; crosshair tooltips; legend for 2+ series. */
import { Bar, BarChart, CartesianGrid, Cell, LabelList, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { EmptyState } from "@/components/ui/misc";
import { fmt, fmtCompact, type Unit } from "@/lib/utils";

const axis = { stroke: "var(--chart-axis)", fontSize: 11, tickLine: false, axisLine: false } as const;

function TooltipBox({ active, payload, label, unit }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border bg-popover px-3 py-2 text-xs shadow-md">
      <p className="mb-1 font-medium">{label}</p>
      {payload.map((p: any) => (
        <div key={p.dataKey} className="flex items-center justify-between gap-4">
          <span className="flex items-center gap-1.5"><span className="size-2 rounded-full" style={{ background: p.color }} />{p.name}</span>
          <span className="num font-medium">{fmt(p.value, p.payload?.__units?.[p.dataKey] ?? unit)}</span>
        </div>
      ))}
    </div>
  );
}

export type SeriesDef = { key: string; label: string; color: string };

export function LineSeriesChart({ data, xKey = "label", series, unit = "num", height = 260 }: {
  data: any[] | undefined; xKey?: string; series: SeriesDef[]; unit?: Unit; height?: number;
}) {
  const has = data?.some((d) => series.some((s) => d[s.key] != null));
  if (!has) return <EmptyState title="No data for this period">Upload reports covering this period to see the trend.</EmptyState>;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
        <XAxis dataKey={xKey} {...axis} minTickGap={24} />
        <YAxis {...axis} width={56} tickFormatter={(v) => (unit === "inr" ? `₹${fmtCompact(v)}` : unit === "pct" ? `${v}%` : unit === "ratio" ? `${v}×` : fmtCompact(v))} />
        <Tooltip content={<TooltipBox unit={unit} />} cursor={{ stroke: "var(--chart-axis)", strokeDasharray: "3 3" }} />
        {series.length > 1 && <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />}
        {series.map((s) => (
          <Line key={s.key} dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "hsl(var(--card))" }} connectNulls={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

export function BarSeriesChart({ data, xKey = "label", series, unit = "num", height = 260, stacked }: {
  data: any[] | undefined; xKey?: string; series: SeriesDef[]; unit?: Unit; height?: number; stacked?: boolean;
}) {
  const has = data?.some((d) => series.some((s) => d[s.key] != null));
  if (!has) return <EmptyState title="No data for this period" />;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }} barGap={2}>
        <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
        <XAxis dataKey={xKey} {...axis} minTickGap={16} />
        <YAxis {...axis} width={56} tickFormatter={(v) => (unit === "inr" ? `₹${fmtCompact(v)}` : fmtCompact(v))} />
        <Tooltip content={<TooltipBox unit={unit} />} cursor={{ fill: "hsl(var(--muted))", opacity: 0.6 }} />
        {series.length > 1 && <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />}
        {series.map((s) => (
          <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} radius={stacked ? 0 : [4, 4, 0, 0]} stackId={stacked ? "a" : undefined}
            stroke="hsl(var(--card))" strokeWidth={stacked ? 2 : 0} maxBarSize={36} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Horizontal ranked bars: one measure across categories; colour = entity identity. */
export function RankBars({ data, labelKey, valueKey, unit = "inr", colorOf, height }: {
  data: any[] | undefined; labelKey: string; valueKey: string; unit?: Unit; colorOf?: (row: any) => string; height?: number;
}) {
  const rows = (data ?? []).filter((d) => d[valueKey] != null);
  if (!rows.length) return <EmptyState title="No data for this period" />;
  return (
    <ResponsiveContainer width="100%" height={height ?? Math.max(120, rows.length * 34 + 16)}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 72, left: 8, bottom: 4 }}>
        <XAxis type="number" hide />
        <YAxis type="category" dataKey={labelKey} {...axis} width={170} interval={0} tick={{ fill: "hsl(var(--foreground))", fontSize: 12 }}
          tickFormatter={(v: string) => (String(v).length > 26 ? `${String(v).slice(0, 25)}…` : v)} />
        <Tooltip content={<TooltipBox unit={unit} />} cursor={{ fill: "hsl(var(--muted))", opacity: 0.6 }} />
        <Bar dataKey={valueKey} name="Value" radius={[0, 4, 4, 0]} maxBarSize={22}>
          {rows.map((r, i) => <Cell key={i} fill={colorOf ? colorOf(r) : "var(--series-1)"} />)}
          <LabelList dataKey={valueKey} position="right" formatter={(v: any) => fmt(v as number, unit)} style={{ fill: "hsl(var(--foreground))", fontSize: 11 }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
