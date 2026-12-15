"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  LogIn,
  ShieldCheck,
  UserPlus,
} from "lucide-react";

import { useAuth } from "@/context/AuthContext";
import {
  bootstrapInitialAdmin,
  getBootstrapStatus,
  type BootstrapStatus,
} from "@/lib/authApi";

function LoginFormInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { login } = useAuth();

  const [statusInfo, setStatusInfo] = useState<BootstrapStatus | null>(null);
  const [mode, setMode] = useState<"signin" | "bootstrap">("signin");

  // Sign-in state
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Initial Admin Setup state (ONLY visible when Admins == 0)
  const [setupKey, setSetupKey] = useState("");
  const [adminName, setAdminName] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminPassword, setAdminPassword] = useState("");
  const [adminConfirmPassword, setAdminConfirmPassword] = useState("");

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const info = await getBootstrapStatus();
        if (active) setStatusInfo(info);
      } catch {
        // Backend unreachable or offline — keep standard sign-in form
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const pwChecks = useMemo(
    () => [
      { label: "10+ chars", ok: adminPassword.length >= 10 },
      {
        label: "Upper & lower",
        ok: /[A-Z]/.test(adminPassword) && /[a-z]/.test(adminPassword),
      },
      { label: "Digit", ok: /\d/.test(adminPassword) },
      { label: "Symbol", ok: /[^A-Za-z0-9\s]/.test(adminPassword) },
      {
        label: "Match",
        ok: adminPassword.length > 0 && adminPassword === adminConfirmPassword,
      },
    ],
    [adminPassword, adminConfirmPassword]
  );

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);

    if (!email.trim() || !password) {
      setError("Please enter both email and password.");
      return;
    }

    setBusy(true);
    try {
      await login(email.trim(), password);
      const nextUrl = searchParams.get("next");
      const safeNext =
        nextUrl && nextUrl.startsWith("/") && !nextUrl.startsWith("//")
          ? nextUrl
          : "/";
      router.replace(safeNext);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to sign in. Verify your credentials."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleBootstrapAdmin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);

    if (pwChecks.some((c) => !c.ok)) {
      setError("Please satisfy all password complexity requirements.");
      return;
    }

    setBusy(true);
    try {
      const created = await bootstrapInitialAdmin({
        bootstrap_secret: setupKey,
        full_name: adminName.trim(),
        email: adminEmail.trim(),
        password: adminPassword,
        confirm_password: adminConfirmPassword,
      });
      setStatusInfo((prev) =>
        prev ? { ...prev, needs_initial_admin: false } : prev
      );
      setEmail(created.email);
      setPassword("");
      setSetupKey("");
      setAdminPassword("");
      setAdminConfirmPassword("");
      setMode("signin");
      setSuccessMsg(
        `Administrator account created for ${created.email}. Sign in below to enter SuperScout.`
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Initial Administrator setup failed."
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-[#050d1a]">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center space-y-2">
          <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-emerald-400 to-emerald-600 flex items-center justify-center mx-auto shadow-lg">
            <span className="text-slate-950 font-bold text-lg">S</span>
          </div>
          <h1 className="text-xl font-bold text-white tracking-tight">
            {mode === "bootstrap"
              ? "Initial Administrator Setup"
              : "Sign in to SuperScout"}
          </h1>
          <p className="text-xs text-slate-400">
            Franchise Cricket Scouting &amp; Decision Intelligence
          </p>
        </div>

        <div className="rounded-2xl border border-white/[0.08] bg-[#0B1220]/90 p-6 sm:p-7 shadow-xl space-y-5">
          {statusInfo?.needs_initial_admin && (
            <div className="flex rounded-xl border border-white/[0.08] bg-[#050d1a] p-1">
              <button
                type="button"
                onClick={() => {
                  setMode("signin");
                  setError(null);
                }}
                className={`flex-1 py-1.5 rounded-lg text-xs font-semibold transition ${
                  mode === "signin"
                    ? "bg-emerald-500 text-slate-950"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("bootstrap");
                  setError(null);
                }}
                className={`flex-1 py-1.5 rounded-lg text-xs font-semibold transition ${
                  mode === "bootstrap"
                    ? "bg-amber-400 text-slate-950"
                    : "text-amber-300 hover:text-amber-200"
                }`}
              >
                Create First Admin
              </button>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="p-3.5 rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-300 text-xs flex items-start gap-2.5"
            >
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {successMsg && (
            <div className="p-3.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-200 text-xs flex items-start gap-2.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              <span>{successMsg}</span>
            </div>
          )}

          {mode === "signin" && (
            <form onSubmit={handleSignIn} className="space-y-4">
              <div>
                <label
                  htmlFor="login-email"
                  className="block text-xs font-medium text-slate-300 mb-1.5"
                >
                  Email Address
                </label>
                <input
                  id="login-email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="admin@franchise.com"
                  className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3.5 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
                />
              </div>

              <div>
                <label
                  htmlFor="login-password"
                  className="block text-xs font-medium text-slate-300 mb-1.5"
                >
                  Password
                </label>
                <div className="relative">
                  <input
                    id="login-password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="current-password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                    className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] pl-3.5 pr-10 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200"
                  >
                    {showPassword ? (
                      <EyeOff className="w-4 h-4" />
                    ) : (
                      <Eye className="w-4 h-4" />
                    )}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={busy}
                className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 disabled:bg-slate-700 disabled:text-slate-400 text-slate-950 font-semibold text-sm transition"
              >
                <LogIn className="w-4 h-4" />
                {busy ? "Signing in..." : "Sign In"}
              </button>
            </form>
          )}

          {mode === "bootstrap" && statusInfo?.needs_initial_admin && (
            <>
              {!statusInfo.bootstrap_secret_configured ? (
                <div className="space-y-3 text-xs text-slate-300 leading-relaxed">
                  <div className="p-3.5 rounded-xl border border-amber-500/30 bg-amber-500/10 text-amber-200 flex items-start gap-2.5">
                    <KeyRound className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-semibold">
                        Server Setup Key Not Configured
                      </p>
                      <p className="mt-1 text-amber-100/80">
                        To prevent unauthorized visitors from claiming the first
                        Administrator account, either add{" "}
                        <code className="font-mono text-white">
                          ADMIN_BOOTSTRAP_SECRET
                        </code>{" "}
                        to <code className="font-mono text-white">.env</code> and
                        restart the backend, or run the server CLI:
                      </p>
                    </div>
                  </div>
                  <pre className="p-3 rounded-xl bg-[#050d1a] border border-white/[0.08] font-mono text-[11px] text-emerald-300 overflow-x-auto">
{`python -m app.services.auth.cli create-admin \\
  --email admin@domain.com --name "Admin"`}
                  </pre>
                </div>
              ) : (
                <form onSubmit={handleBootstrapAdmin} className="space-y-3.5">
                  <p className="text-[11px] text-amber-200/90 bg-amber-500/10 border border-amber-500/20 rounded-xl p-3">
                    One-time setup (available only while zero Administrators exist).
                    Requires your server <code className="font-mono">ADMIN_BOOTSTRAP_SECRET</code>.
                  </p>
                  <div>
                    <label className="block text-xs font-medium text-slate-300 mb-1">
                      Setup Key (ADMIN_BOOTSTRAP_SECRET)
                    </label>
                    <input
                      type="password"
                      required
                      value={setupKey}
                      onChange={(e) => setSetupKey(e.target.value)}
                      placeholder="Server setup secret from .env"
                      className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3 py-2 text-xs text-white focus:outline-none focus:border-amber-400"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-300 mb-1">
                      Administrator Name
                    </label>
                    <input
                      type="text"
                      required
                      minLength={2}
                      value={adminName}
                      onChange={(e) => setAdminName(e.target.value)}
                      placeholder="Platform Administrator"
                      className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3 py-2 text-xs text-white focus:outline-none focus:border-emerald-400"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-300 mb-1">
                      Administrator Email
                    </label>
                    <input
                      type="email"
                      required
                      value={adminEmail}
                      onChange={(e) => setAdminEmail(e.target.value)}
                      placeholder="admin@franchise.com"
                      className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3 py-2 text-xs text-white focus:outline-none focus:border-emerald-400"
                    />
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-medium text-slate-300 mb-1">
                        Password
                      </label>
                      <input
                        type="password"
                        required
                        minLength={10}
                        value={adminPassword}
                        onChange={(e) => setAdminPassword(e.target.value)}
                        className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3 py-2 text-xs text-white focus:outline-none focus:border-emerald-400"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-slate-300 mb-1">
                        Confirm Password
                      </label>
                      <input
                        type="password"
                        required
                        minLength={10}
                        value={adminConfirmPassword}
                        onChange={(e) => setAdminConfirmPassword(e.target.value)}
                        className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3 py-2 text-xs text-white focus:outline-none focus:border-emerald-400"
                      />
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {pwChecks.map((c) => (
                      <span
                        key={c.label}
                        className={`text-[10px] px-2 py-0.5 rounded-md border ${
                          c.ok
                            ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                            : "border-white/[0.08] text-slate-500"
                        }`}
                      >
                        {c.label}
                      </span>
                    ))}
                  </div>
                  <button
                    type="submit"
                    disabled={busy}
                    className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-amber-400 hover:bg-amber-300 disabled:bg-slate-700 disabled:text-slate-400 text-slate-950 font-semibold text-xs transition"
                  >
                    <UserPlus className="w-4 h-4" />
                    {busy ? "Creating Administrator..." : "Create Administrator Account"}
                  </button>
                </form>
              )}
            </>
          )}

          <div className="pt-4 border-t border-white/[0.06] flex items-center justify-between text-xs text-slate-400">
            {statusInfo?.public_registration_enabled ? (
              <>
                <span>Need a Read-only account?</span>
                <Link
                  href="/register"
                  className="text-emerald-400 hover:text-emerald-300 font-medium"
                >
                  Register →
                </Link>
              </>
            ) : (
              <span className="text-[11px] text-slate-400">
                Private platform: user accounts are created only by an Administrator.
              </span>
            )}
          </div>
        </div>

        <div className="flex items-center justify-center gap-2 text-[11px] text-slate-500">
          <Lock className="w-3.5 h-3.5" />
          <span>Protected by Argon2id, HttpOnly Refresh Sessions &amp; RBAC</span>
          <ShieldCheck className="w-3.5 h-3.5 text-emerald-500/70" />
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen flex items-center justify-center bg-[#050d1a] text-xs text-slate-400">
          Loading sign-in...
        </div>
      }
    >
      <LoginFormInner />
    </Suspense>
  );
}
