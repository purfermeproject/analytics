"use client";
import { ThemeProvider } from "next-themes";
import { Suspense } from "react";
import { Toaster } from "sonner";
import { AppShell } from "@/components/shell";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider attribute="class" defaultTheme="light" enableSystem>
      <Suspense>
        <AppShell>{children}</AppShell>
      </Suspense>
      <Toaster richColors position="top-right" />
    </ThemeProvider>
  );
}
