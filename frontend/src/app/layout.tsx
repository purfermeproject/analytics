import type { Metadata } from "next";
import { EB_Garamond, Inter } from "next/font/google";
import "./globals.css";
import { Providers } from "./providers";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const garamond = EB_Garamond({ subsets: ["latin"], variable: "--font-garamond", weight: ["500", "600", "700"] });

export const metadata: Metadata = { title: "Pur’ Ferme Analytics", description: "Business intelligence for Purferme Project Private Limited" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN" suppressHydrationWarning>
      <body className={`${inter.variable} ${garamond.variable} font-sans`}>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
