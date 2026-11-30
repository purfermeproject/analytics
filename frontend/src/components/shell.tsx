"use client";
import {
  BarChart3, Boxes, CalendarDays, ChevronsLeft, ChevronsRight, CloudUpload, FileSpreadsheet, Gauge, History, Layers, LogOut, Megaphone,
  IndianRupee, Menu, Moon, Package, Settings, ShoppingCart, Sun, Target, TrendingUp, Wallet, Wand2,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useTheme } from "next-themes";
import * as React from "react";
import { API_URL, useApi } from "@/lib/api";
import { useFilters } from "@/lib/filters";
import { authEnabled, authMode, localToken, setLocalToken, signOut, supabase } from "@/lib/supabase";
import { cn } from "@/lib/utils";
import { FilterBar } from "./filter-bar";

export type Me = { id: string; email: string; role: string; full_name?: string; permissions: string[] };
const MeContext = React.createContext<Me | null>(null);
export const useMe = () => React.useContext(MeContext);
export const useCan = () => {
  const me = useMe();
  return (p: string) => !!me?.permissions.includes(p);
};

export const NAV = [
  { href: "/ad-spend", label: "Ad Spend & Recharges", icon: IndianRupee, perm: "view_advertising", simple: true },
  { href: "/events", label: "Events", icon: CalendarDays, perm: "view_advertising", simple: true },
  { href: "/", label: "Executive Overview", icon: Gauge, perm: "view_overview", filters: true },
  { href: "/upload", label: "Upload Reports", icon: CloudUpload, perm: "upload", simple: true },
  { href: "/sales", label: "Sales Analytics", icon: ShoppingCart, perm: "view_sales", filters: true },
  { href: "/advertising", label: "Advertising Analytics", icon: Megaphone, perm: "view_advertising", filters: "ads" },
  { href: "/platforms", label: "Platform Analytics", icon: Layers, perm: "view_platforms", filters: true },
  { href: "/products", label: "Product Analytics", icon: Package, perm: "view_products", filters: true },
  { href: "/campaigns", label: "Campaign Analytics", icon: Target, perm: "view_advertising", filters: "ads" },
  { href: "/profitability", label: "Profitability", icon: Wallet, perm: "view_profitability", filters: true },
  { href: "/inventory", label: "Inventory Analytics", icon: Boxes, perm: "view_inventory", filters: true },
  { href: "/growth", label: "Growth Analysis", icon: TrendingUp, perm: "view_growth", filters: true },
  { href: "/reports", label: "Reports", icon: FileSpreadsheet, perm: "export", filters: true },
  { href: "/imports", label: "Import History", icon: History, perm: "view_imports", simple: true },
  { href: "/product-master", label: "Product Master", icon: BarChart3, perm: "view_products" },
  { href: "/data-mapping", label: "Data Mapping", icon: Wand2, perm: "view_imports" },
  { href: "/settings", label: "Settings", icon: Settings, perm: "view_overview", simple: true },
];

function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  const [mounted, setMounted] = React.useState(false);
  React.useEffect(() => setMounted(true), []);
  return (
    <button aria-label="Toggle dark mode" onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")} className="rounded-md p-2 hover:bg-accent">
      {mounted && resolvedTheme === "dark" ? <Sun className="size-4" /> : <Moon className="size-4" />}
    </button>
  );
}

function Sidebar({ collapsed, setCollapsed, mobileOpen, setMobileOpen, simple, setSimple }: { collapsed: boolean; setCollapsed: (v: boolean) => void; mobileOpen: boolean; setMobileOpen: (v: boolean) => void; simple: boolean; setSimple: (v: boolean) => void }) {
  const pathname = usePathname();
  const can = useCan();
  const { carry } = useFilters();
  return (
    <>
      {mobileOpen && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setMobileOpen(false)} />}
      <aside className={cn("fixed inset-y-0 left-0 z-40 flex flex-col border-r bg-card transition-all lg:sticky lg:top-0 lg:h-screen lg:translate-x-0",
        collapsed ? "w-16" : "w-64", mobileOpen ? "translate-x-0" : "-translate-x-full")}>
        <div className="flex h-14 items-center gap-2 border-b px-4">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-md bg-brand-plum font-serif text-sm font-bold text-brand-cream">PF</div>
          {!collapsed && <div className="leading-tight"><p className="font-serif text-base font-semibold">Pur’ Ferme</p><p className="text-[10px] uppercase tracking-widest text-muted-foreground">Analytics</p></div>}
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto p-2">
          {NAV.filter((n) => !simple || (n as any).simple).map((n) => {
            const active = n.href === "/" ? pathname === "/" : pathname.startsWith(n.href);
            const allowed = can(n.perm);
            const Icon = n.icon;
            return (
              <Link key={n.href} href={n.filters ? `${n.href}${carry}` : n.href} onClick={() => setMobileOpen(false)} title={collapsed ? n.label : undefined}
                className={cn("flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors",
                  active ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-accent hover:text-foreground",
                  !allowed && "pointer-events-none opacity-40")}>
                <Icon className="size-4 shrink-0" />
                {!collapsed && <span className="truncate">{n.label}</span>}
              </Link>
            );
          })}
        </nav>
        <button onClick={() => setSimple(!simple)} className="flex items-center gap-2 border-t px-4 py-3 text-xs text-muted-foreground hover:text-foreground">
          {!collapsed && (simple ? "Show all sections" : "Simple menu")}
          {collapsed && (simple ? "+" : "−")}
        </button>
        <button onClick={() => setCollapsed(!collapsed)} className="hidden items-center gap-2 border-t px-4 py-3 text-xs text-muted-foreground hover:text-foreground lg:flex" aria-label="Collapse sidebar">
          {collapsed ? <ChevronsRight className="size-4" /> : <><ChevronsLeft className="size-4" /> Collapse</>}
        </button>
      </aside>
    </>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [collapsed, setCollapsed] = React.useState(false);
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [simplePref, setSimpleState] = React.useState<boolean | null>(null);
  const simple = simplePref ?? true;
  const [sessionChecked, setSessionChecked] = React.useState(!authEnabled);
  const isLogin = pathname === "/login";

  React.useEffect(() => {
    try {
      setCollapsed(localStorage.getItem("pf.sidebar") === "1");
      setSimpleState(localStorage.getItem("pf.simple") !== "0");
    } catch { /* ignore */ }
  }, []);
  const setSimple = (v: boolean) => { setSimpleState(v); try { localStorage.setItem("pf.simple", v ? "1" : "0"); } catch { /* ignore */ } };
  React.useEffect(() => { if (simplePref === true && pathname === "/") router.replace("/ad-spend"); }, [simplePref, pathname, router]);
  const setC = (v: boolean) => { setCollapsed(v); try { localStorage.setItem("pf.sidebar", v ? "1" : "0"); } catch { /* ignore */ } };

  React.useEffect(() => {
    if (!authEnabled || isLogin) return;
    if (authMode === "local") {
      if (!localToken()) router.replace("/login");
      else setSessionChecked(true);
      return;
    }
    supabase()!.auth.getSession().then(({ data }) => {
      if (!data.session) router.replace("/login");
      else setSessionChecked(true);
    });
  }, [isLogin, router]);

  const { data: me, error } = useApi<Me>(!isLogin && sessionChecked ? "/api/me" : null);
  React.useEffect(() => {
    if (authEnabled && (error as any)?.status === 401) { if (authMode === "local") setLocalToken(null); router.replace("/login"); }
  }, [error, router]);
  if (isLogin) return <>{children}</>;
  const page = NAV.find((n) => (n.href === "/" ? pathname === "/" : pathname.startsWith(n.href)));

  return (
    <MeContext.Provider value={me ?? null}>
      <div className="flex min-h-screen">
        <Sidebar collapsed={collapsed} setCollapsed={setC} mobileOpen={mobileOpen} setMobileOpen={setMobileOpen} simple={simple} setSimple={setSimple} />
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b bg-background/95 px-4 backdrop-blur">
            <button className="rounded-md p-2 hover:bg-accent lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu className="size-4" /></button>
            <h1 className="truncate font-serif text-lg font-semibold">{page?.label ?? "Pur’ Ferme Analytics"}</h1>
            <div className="ml-auto flex items-center gap-2">
              {me && <span className="hidden text-xs text-muted-foreground sm:inline">{me.email} · <span className="capitalize">{me.role}</span></span>}
              <ThemeToggle />
              {authEnabled && (
                <button aria-label="Sign out" className="rounded-md p-2 hover:bg-accent" onClick={async () => { await signOut(); router.replace("/login"); }}>
                  <LogOut className="size-4" />
                </button>
              )}
            </div>
          </header>
          {page?.filters && <FilterBar mode={page.filters === "ads" ? "ads" : "sales"} />}
          <main className="flex-1 space-y-6 p-4 md:p-6">
            {error ? (
              <div className="rounded-lg border border-dashed p-8 text-center text-sm">
                <p className="font-medium">Cannot reach the analytics API</p>
                <p className="mt-1 text-muted-foreground">{error.message}. The website is calling <b>{API_URL}</b>.</p>
                {typeof window !== "undefined" && API_URL.includes("localhost") && !window.location.hostname.includes("localhost") ? (
                  <p className="mt-2 text-muted-foreground">This site was built without <code>NEXT_PUBLIC_API_URL</code>. In Vercel, add it (your backend address) and <code>NEXT_PUBLIC_AUTH_MODE</code> = <code>local</code> to this project&apos;s Environment Variables, then redeploy.</p>
                ) : (
                  <p className="mt-2 text-muted-foreground">Check that the backend is running at that address, and that the backend&apos;s CORS_ORIGINS includes <b>{typeof window !== "undefined" ? window.location.origin : ""}</b>.</p>
                )}
              </div>
            ) : page && me && !me.permissions.includes(page.perm) ? (
              <div className="rounded-lg border border-dashed p-8 text-center text-sm">Your role (<b>{me.role}</b>) does not have access to {page.label}.</div>
            ) : children}
          </main>
        </div>
      </div>
    </MeContext.Provider>
  );
}

export function PageIntro({ children, actions }: { children: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <p className="max-w-3xl text-sm text-muted-foreground">{children}</p>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

