"use client";

import React, { useState } from "react";
import { AlertCircle, CheckCircle2, KeyRound, ShieldCheck, UserCheck } from "lucide-react";

import { Header } from "@/components/dashboard/Header";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { useAuth } from "@/context/AuthContext";
import { changePassword } from "@/lib/authApi";

export default function ProfilePage() {
  const { user, logout } = useAuth();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  if (!user) return null;

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);

    if (newPassword !== confirmNewPassword) {
      setError("New password and confirmation do not match.");
      return;
    }

    setBusy(true);
    try {
      const res = await changePassword({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_new_password: confirmNewPassword,
      });
      setSuccess(res.message);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
      setTimeout(() => {
        void logout();
      }, 1200);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to update password."
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col">
      <Header
        title="Account & Security"
        subtitle="Active session profile, RBAC permissions, and password management"
      />

      <div className="p-6 lg:p-8 max-w-4xl w-full mx-auto grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader className="px-6 py-4 border-b border-white/[0.06] flex items-center gap-2.5">
            <UserCheck className="w-4 h-4 text-emerald-400" />
            <h2 className="text-sm font-semibold text-white">Identity &amp; Role</h2>
          </CardHeader>
          <CardBody className="p-6 space-y-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Full Name</span>
              <span className="text-white font-semibold">{user.full_name}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Email</span>
              <span className="text-slate-200 font-mono">{user.email}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Assigned Role</span>
              <Badge variant="active">{user.role}</Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Last Login</span>
              <span className="text-slate-300">
                {user.last_login_at
                  ? new Date(user.last_login_at).toLocaleString()
                  : "Current session"}
              </span>
            </div>

            <div className="pt-3 border-t border-white/[0.06] space-y-2">
              <p className="text-[11px] uppercase tracking-wider text-slate-400 font-semibold flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
                Effective Backend Permissions ({user.permissions.length})
              </p>
              <div className="flex flex-wrap gap-1.5">
                {user.permissions.map((perm) => (
                  <span
                    key={perm}
                    className="px-2 py-0.5 rounded-md bg-white/[0.05] border border-white/[0.08] font-mono text-[11px] text-slate-300"
                  >
                    {perm}
                  </span>
                ))}
              </div>
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader className="px-6 py-4 border-b border-white/[0.06] flex items-center gap-2.5">
            <KeyRound className="w-4 h-4 text-amber-400" />
            <h2 className="text-sm font-semibold text-white">Change Password</h2>
          </CardHeader>
          <CardBody className="p-6 space-y-4">
            <p className="text-xs text-slate-400">
              Changing your password immediately revokes all active sessions across devices.
            </p>

            {error && (
              <div className="p-3 rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}
            {success && (
              <div className="p-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-300 text-xs flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                <span>{success}</span>
              </div>
            )}

            <form onSubmit={handlePasswordChange} className="space-y-3.5">
              <div>
                <label className="block text-xs text-slate-300 mb-1">
                  Current Password
                </label>
                <input
                  type="password"
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3 py-2 text-xs text-white focus:outline-none focus:border-emerald-400"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-300 mb-1">
                  New Password
                </label>
                <input
                  type="password"
                  required
                  minLength={10}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3 py-2 text-xs text-white focus:outline-none focus:border-emerald-400"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-300 mb-1">
                  Confirm New Password
                </label>
                <input
                  type="password"
                  required
                  minLength={10}
                  value={confirmNewPassword}
                  onChange={(e) => setConfirmNewPassword(e.target.value)}
                  className="w-full rounded-xl border border-white/[0.1] bg-[#050d1a] px-3 py-2 text-xs text-white focus:outline-none focus:border-emerald-400"
                />
              </div>

              <button
                type="submit"
                disabled={busy}
                className="w-full py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 disabled:bg-slate-700 disabled:text-slate-400 text-slate-950 font-semibold text-xs transition"
              >
                {busy ? "Updating..." : "Update Password & Sign Out"}
              </button>
            </form>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
