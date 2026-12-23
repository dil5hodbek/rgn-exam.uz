import type { Metadata } from "next";
import "./globals.css";
import { CursorGlow } from "@/components/landing/cursor-glow";
import { NavigationProgress } from "@/components/navigation-progress";
import { Providers } from "@/components/providers";
import { getLang } from "@/lib/lang-server";

export const metadata: Metadata = {
  title: "Registon O'quv Markazi",
  description: "Registon o'quv markazi o'quvchilari uchun ingliz tili imtihonlari.",
  // iPhone "Add to Home Screen" → opens without Safari's bars (see manifest.ts).
  appleWebApp: { capable: true, title: "Registon", statusBarStyle: "black" },
};

// Orange hexagon trail that follows the mouse. Switched off for now;
// set to true to bring it back.
const CURSOR_TRAIL_ENABLED = false;

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const lang = await getLang();
  return (
    <html lang={lang} suppressHydrationWarning>
      {/* Served from public/ as is; the bundler can't resolve it from globals.css. */}
      {/* eslint-disable-next-line @next/next/no-css-tags */}
      <head><link rel="stylesheet" href="/fonts/fonts.css" /></head>
      <body><Providers lang={lang}><NavigationProgress />{children}{CURSOR_TRAIL_ENABLED && <CursorGlow />}</Providers></body>
    </html>
  );
}
