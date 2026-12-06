import type { Metadata } from "next";
import { Inter } from "next/font/google";

import { AuthProvider } from "@/context/AuthContext";
import { AppShell } from "@/components/auth/AppShell";
import "./globals.css";

// ── Font ────────────────────────────────────────────────────────────────────
const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

// ── Metadata ─────────────────────────────────────────────────────────────────
export const metadata: Metadata = {
  title: {
    default: "SuperScout — Cricket Intelligence Platform",
    template: "%s | SuperScout",
  },
  description:
    "AI-powered cricket auction and match intelligence platform. Scout smarter, build stronger, play better.",
  keywords: [
    "cricket",
    "IPL",
    "auction",
    "analytics",
    "player intelligence",
    "squad building",
    "match strategy",
  ],
  robots: {
    index: false, // Private platform — do not index
    follow: false,
  },
};

// ── Root Layout ───────────────────────────────────────────────────────────────
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="flex h-screen overflow-hidden bg-[#050d1a]">
        <AuthProvider>
          <AppShell>{children}</AppShell>
        </AuthProvider>
      </body>
    </html>
  );
}
