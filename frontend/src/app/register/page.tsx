"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { AlertCircle, CheckCircle2, Eye, EyeOff, Lock, Shield, UserPlus } from "lucide-react";

import { getBootstrapStatus, registerUser } from "@/lib/authApi";

export default function RegisterPage() {
  const [publicAllowed, setPublicAllowed] = useState<boolean | null>(null);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const info = await getBootstrapStatus();
        if (active) setPublicAllowed(info.public_registration_enabled);
      } catch {
        if (active) setPublicAllowed(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const checks = useMemo(
    () => [
      { label: "10+ characters", ok: password.length >= 10 },
      { label: "Uppercase & lowercase", ok: /[A-Z]/.test(password) && /[a-z]/.test(password) },
      { label: "Digit included", ok: /\d/.test(password) },
      { label: "Special symbol", ok: /[^A-Za-z0-9\s]/.test(password) },
      { label: "Passwords match", ok: password.length > 0 && password === confirmPassword },
    ],
    [password, confirmPassword]
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);

    if (checks.some((c) => !c.ok)) {
      setError("Please satisfy all password requirements before registering.");
      return;
    }

    setBusy(true);
    try {
      const created = await registerUser({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        confirm_password: confirmPassword,
      });
      setSuccessMsg(
        `Account created for ${created.email} (${created.role}). An Administrator can upgrade your role after sign-in.`
      );
      setPassword("");
      setConfirmPassword("");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to register account."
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
            {publicAllowed ? "Create SuperScout Account" : "Administrator-Provisioned Access"}
          </h1>
          <p className="text-xs text-slate-400">
            SuperScout Franchise Cricket Intelligence
          </p>
        </div>

        <div className="rounded-2xl border border-white/[0.08] bg-[#0B1220]/90 p-6 sm:p-7 shadow-xl space-y-5">
          {publicAllowed === null ? (
            <div className="py-8 text-center text-xs text-slate-400">
              Checking registration policy...
            </div>
          ) : !publicAllowed ? (
            <div className="space-y-4 text-center">
              <div className="w-10 h-10 rounded-full bg-amber-500/15 border border-amber-500/30 flex items-center justify-center mx-auto">
                <Lock className="w-4 h-4 text-amber-400" />
              </div>
              <div className="space-y-1.5">
                <h2 className="text-sm font-semibold text-white">
                  Public Self-Registration Is Disabled
                </h2>
                <p className="text-xs text-slate-400 leading-relaxed">
                  SuperScout is restricted to authorized franchise staff. User and
                  Administrator accounts are provisioned exclusively by an
                  Administrator.
                </p>
              </div>
              <Link
                href="/login"
                className="inline-flex items-center justify-center px-4 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-semibold text-xs transition"
              >
                Back to Sign In
              </Link>
            </div>
          ) : (
            <>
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
                <div className="p-3.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-200 text-xs space-y-2">
                  <div className="flex items-start gap-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                    <span>{successMsg}</span>
                  </div>
                  <Link
                    href="/login"
                    className="inline-block text-emerald-300 font-semibold underline"
                  >
                    Proceed to Sign In →
                  </Link>
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <label
                    htmlFor="reg-name"
                    className="block text-xs font-medium text-slate-300 mb-1.5"
                  >
                    Full Name
                  </label>
                  <input
                    id="reg-name"
                    type="text"
                    required
                    minLength={2}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Priya Sharma"
                    className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3.5 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
                  />
                </div>

                <div>
                  <label
                    htmlFor="reg-email"
                    className="block text-xs font-medium text-slate-300 mb-1.5"
                  >
                    Work Email
                  </label>
                  <input
                    id="reg-email"
                    type="email"
                    autoComplete="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="priya@franchise.com"
                    className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3.5 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
                  />
                </div>

                <div>
                  <label
                    htmlFor="reg-password"
                    className="block text-xs font-medium text-slate-300 mb-1.5"
                  >
                    Password
                  </label>
                  <div className="relative">
                    <input
                      id="reg-password"
                      type={showPassword ? "text" : "password"}
                      autoComplete="new-password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Min 10 characters"
                      className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] pl-3.5 pr-10 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="reg-confirm"
                    className="block text-xs font-medium text-slate-300 mb-1.5"
                  >
                    Confirm Password
                  </label>
                  <input
                    id="reg-confirm"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    required
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Repeat password"
                    className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3.5 py-2.5 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
                  />
                </div>

                <div className="grid grid-cols-2 gap-1.5 pt-1">
                  {checks.map((c) => (
                    <div
                      key={c.label}
                      className={`flex items-center gap-1.5 text-[11px] ${
                        c.ok ? "text-emerald-400" : "text-slate-500"
                      }`}
                    >
                      <CheckCircle2 className="w-3 h-3 shrink-0" />
                      <span>{c.label}</span>
                    </div>
                  ))}
                </div>

                <button
                  type="submit"
                  disabled={busy}
                  className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 disabled:bg-slate-700 disabled:text-slate-400 text-slate-950 font-semibold text-sm transition"
                >
                  <UserPlus className="w-4 h-4" />
                  {busy ? "Creating account..." : "Create Account"}
                </button>
              </form>

              <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] flex items-start gap-2 text-[11px] text-slate-400">
                <Shield className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                <span>
                  Role upgrades (`Scout`, `Analyst`, `Administrator`) are strictly
                  controlled by an authorized Administrator.
                </span>
              </div>

              <div className="pt-2 border-t border-white/[0.06] flex items-center justify-between text-xs text-slate-400">
                <span>Already have an account?</span>
                <Link
                  href="/login"
                  className="text-emerald-400 hover:text-emerald-300 font-medium"
                >
                  Sign In →
                </Link>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
