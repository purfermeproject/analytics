"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { API_URL } from "@/lib/api";
import { authEnabled, authMode, setLocalToken, supabase } from "@/lib/supabase";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const signIn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authEnabled) { router.replace("/"); return; }
    setBusy(true);
    try {
      if (authMode === "local") {
        const res = await fetch(`${API_URL}/api/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }) });
        const body = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(body.detail || "Sign-in failed");
        setLocalToken(body.token);
        router.replace("/");
        return;
      }
      const { error } = password
        ? await supabase()!.auth.signInWithPassword({ email, password })
        : await supabase()!.auth.signInWithOtp({ email, options: { emailRedirectTo: window.location.origin } });
      if (error) throw error;
      if (password) router.replace("/"); else toast.success("Check your email for a sign-in link.");
    } catch (err: any) {
      toast.error(err.message === "Failed to fetch" ? "Cannot reach the server — it may be waking up, try again in a minute." : err.message);
    } finally { setBusy(false); }
  };
  return (
    <div className="flex min-h-screen items-center justify-center bg-brand-cream p-4 dark:bg-background">
      <form onSubmit={signIn} className="w-full max-w-sm space-y-4 rounded-xl border bg-card p-8 shadow-sm">
        <div className="text-center">
          <div className="mx-auto flex size-12 items-center justify-center rounded-lg bg-brand-plum font-serif text-lg font-bold text-brand-cream">PF</div>
          <h1 className="mt-3 font-serif text-2xl font-semibold">Pur’ Ferme Analytics</h1>
          <p className="text-xs text-muted-foreground">Sign in with your company account</p>
        </div>
        {!authEnabled && <p className="rounded-md bg-secondary p-2 text-xs">Login is disabled in this environment (local development).</p>}
        <div className="space-y-1"><Label htmlFor="email">Email</Label><Input id="email" type="email" autoComplete="username" required={authEnabled} value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div className="space-y-1"><Label htmlFor="password">Password{authMode === "supabase" && " (leave empty for an email link)"}</Label>
          <Input id="password" type="password" autoComplete="current-password" required={authMode === "local"} value={password} onChange={(e) => setPassword(e.target.value)} /></div>
        <Button type="submit" className="w-full" disabled={busy}>{busy ? "Signing in…" : authMode === "supabase" && !password ? "Email me a sign-in link" : "Sign in"}</Button>
        {authMode === "local" && <p className="text-center text-[11px] text-muted-foreground">Forgot your password? Ask an administrator to reset it.</p>}
      </form>
    </div>
  );
}
