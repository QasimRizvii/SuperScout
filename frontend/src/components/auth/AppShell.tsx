"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ShieldAlert } from "lucide-react";

import { Sidebar } from "@/components/dashboard/Sidebar";
import { useAuth } from "@/context/AuthContext";

const PUBLIC_PATHS = new Set(["/login", "/register"]);

function requiredPermissionForPath(pathname: string): string | null {
  if (pathname.startsWith("/admin")) return "users:manage";
  if (pathname.startsWith("/data-centre")) return "data_centre:read";
  if (pathname.startsWith("/scouting")) return "scouting:read";
  return null;
}

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, hasPermission } = useAuth();

  const isPublic = PUBLIC_PATHS.has(pathname);

  useEffect(() => {
    if (loading) return;
    if (!isPublic && !user) {
      const next = pathname && pathname !== "/" ? `?next=${encodeURIComponent(pathname)}` : "";
      router.replace(`/login${next}`);
    }
  }, [isPublic, loading, pathname, router, user]);

  if (isPublic) {
    return (
      <main className="flex-1 min-h-screen overflow-y-auto bg-[#050d1a]">
        {children}
      </main>
    );
  }

  if (loading) {
    return (
      <main className="flex-1 min-h-screen flex items-center justify-center bg-[#050d1a] p-6">
        <div className="flex flex-col items-center gap-3 text-slate-400 text-xs">
          <div className="w-8 h-8 rounded-full border-2 border-emerald-500/30 border-t-emerald-400 animate-spin" />
          <span>Verifying session security...</span>
        </div>
      </main>
    );
  }

  if (!user) {
    return (
      <main className="flex-1 min-h-screen flex items-center justify-center bg-[#050d1a] p-6">
        <div className="text-center space-y-2 text-xs text-slate-400">
          <p>Authentication required. Redirecting to sign in...</p>
          <Link href="/login" className="text-emerald-400 underline">
            Go to Sign In
          </Link>
        </div>
      </main>
    );
  }

  const reqPerm = requiredPermissionForPath(pathname);
  const authorized = reqPerm === null || hasPermission(reqPerm);

  return (
    <>
      <Sidebar />
      <main className="flex-1 flex flex-col min-w-0 overflow-y-auto bg-[#050d1a]">
        {authorized ? (
          children
        ) : (
          <div className="flex-1 flex items-center justify-center p-6">
            <div className="max-w-md w-full rounded-2xl border border-rose-500/25 bg-rose-950/10 p-6 text-center space-y-4">
              <div className="w-11 h-11 rounded-full bg-rose-500/15 border border-rose-500/30 flex items-center justify-center mx-auto">
                <ShieldAlert className="w-5 h-5 text-rose-400" />
              </div>
              <div>
                <h1 className="text-base font-semibold text-white">
                  Access Restricted (403)
                </h1>
                <p className="text-xs text-slate-400 mt-1.5 leading-relaxed">
                  Your current role (<span className="text-slate-200 font-mono">{user.role}</span>)
                  does not include permission to access this module.
                </p>
              </div>
              <Link
                href="/"
                className="inline-flex items-center justify-center px-4 py-2 rounded-xl bg-white/[0.06] hover:bg-white/[0.1] border border-white/[0.08] text-xs font-medium text-white transition"
              >
                Return to Dashboard
              </Link>
            </div>
          </div>
        )}
      </main>
    </>
  );
};
