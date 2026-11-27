"use client";
import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const anon = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

/** Login mode: "local" = the app's own email/password login (plain PostgreSQL hosting),
 *  "supabase" = Supabase Auth (anon key only), "none" = local development without login.
 *  All data access goes through the FastAPI backend. */
export const authMode: "local" | "supabase" | "none" =
  (process.env.NEXT_PUBLIC_AUTH_MODE as "local" | "supabase" | "none" | undefined) || (url && anon ? "supabase" : "none");
export const authEnabled = authMode !== "none";
const TOKEN_KEY = "pf.token";

export function localToken(): string | null {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
}
export function setLocalToken(t: string | null) {
  try { if (t) localStorage.setItem(TOKEN_KEY, t); else localStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ }
}

let client: SupabaseClient | null = null;
export function supabase(): SupabaseClient | null {
  if (authMode !== "supabase") return null;
  if (!client) client = createClient(url!, anon!, { auth: { persistSession: true, autoRefreshToken: true } });
  return client;
}

export async function accessToken(): Promise<string | null> {
  if (authMode === "local") return localToken();
  const sb = supabase();
  if (!sb) return null;
  const { data } = await sb.auth.getSession();
  return data.session?.access_token ?? null;
}

export async function signOut() {
  if (authMode === "local") setLocalToken(null);
  else if (authMode === "supabase") await supabase()!.auth.signOut();
}
