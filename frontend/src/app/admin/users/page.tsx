"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  RefreshCw,
  Search,
  Shield,
  UserPlus,
  Users,
} from "lucide-react";

import { Header } from "@/components/dashboard/Header";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { useAuth } from "@/context/AuthContext";
import {
  adminCreateUser,
  adminListAuditLogs,
  adminListUsers,
  adminUpdateUserRole,
  adminUpdateUserStatus,
} from "@/lib/authApi";
import type { AuditLogItem, AuthUser, UserRole } from "@/types/auth";

const ROLE_OPTIONS: { value: UserRole; label: string }[] = [
  { value: "admin", label: "Administrator" },
  { value: "scout", label: "Scout" },
  { value: "analyst", label: "Analyst" },
  { value: "read_only", label: "Read-only" },
];

export default function AdminUsersPage() {
  const { user: currentUser } = useAuth();
  const [tab, setTab] = useState<"users" | "audit">("users");

  const [users, setUsers] = useState<AuthUser[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [auditActionFilter, setAuditActionFilter] = useState("");
  const [busyUserId, setBusyUserId] = useState<number | null>(null);

  // Admin Create Account form state
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newRole, setNewRole] = useState<UserRole>("scout");
  const [newPassword, setNewPassword] = useState("");
  const [newConfirmPassword, setNewConfirmPassword] = useState("");
  const [newIsActive, setNewIsActive] = useState(true);
  const [creating, setCreating] = useState(false);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminListUsers({
        page: 1,
        page_size: 100,
        search: search.trim() || undefined,
        role: roleFilter || undefined,
        is_active: statusFilter || undefined,
      });
      setUsers(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load users.");
    } finally {
      setLoading(false);
    }
  }, [roleFilter, search, statusFilter]);

  const loadAudit = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminListAuditLogs({
        page: 1,
        page_size: 100,
        action: auditActionFilter.trim() || undefined,
      });
      setAuditLogs(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audit logs.");
    } finally {
      setLoading(false);
    }
  }, [auditActionFilter]);

  useEffect(() => {
    if (tab === "users") {
      void loadUsers();
    } else {
      void loadAudit();
    }
  }, [tab, loadUsers, loadAudit]);

  const handleRoleChange = async (target: AuthUser, newRole: UserRole) => {
    setError(null);
    setFeedback(null);
    setBusyUserId(target.id);
    try {
      const updated = await adminUpdateUserRole(target.id, newRole);
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
      setFeedback(`Updated ${updated.email} role to ${updated.role}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Role change failed.");
    } finally {
      setBusyUserId(null);
    }
  };

  const handleToggleStatus = async (target: AuthUser) => {
    setError(null);
    setFeedback(null);
    setBusyUserId(target.id);
    try {
      const updated = await adminUpdateUserStatus(target.id, !target.is_active);
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
      setFeedback(
        `${updated.email} is now ${updated.is_active ? "active" : "deactivated"}.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Status update failed.");
    } finally {
      setBusyUserId(null);
    }
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setFeedback(null);
    if (newPassword !== newConfirmPassword) {
      setError("Password and confirmation password do not match.");
      return;
    }
    setCreating(true);
    try {
      const created = await adminCreateUser({
        full_name: newName.trim(),
        email: newEmail.trim(),
        password: newPassword,
        confirm_password: newConfirmPassword,
        role: newRole,
        is_active: newIsActive,
      });
      setUsers((prev) => [created, ...prev]);
      setFeedback(`Created ${created.role} account for ${created.email}.`);
      setNewName("");
      setNewEmail("");
      setNewPassword("");
      setNewConfirmPassword("");
      setShowCreateForm(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create user.");
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col">
      <Header
        title="Administration & Audit"
        subtitle="Administrator-only user roles, account status, and security audit trail"
      />

      <div className="p-6 lg:p-8 space-y-6 max-w-[1440px] w-full mx-auto">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setTab("users")}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition ${
                tab === "users"
                  ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                  : "text-slate-400 hover:text-white hover:bg-white/[0.04]"
              }`}
            >
              <Users className="w-3.5 h-3.5" />
              User Management
            </button>
            <button
              type="button"
              onClick={() => setTab("audit")}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition ${
                tab === "audit"
                  ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                  : "text-slate-400 hover:text-white hover:bg-white/[0.04]"
              }`}
            >
              <FileText className="w-3.5 h-3.5" />
              Security Audit Log
            </button>
          </div>

          <div className="flex items-center gap-2">
            {tab === "users" && (
              <button
                type="button"
                onClick={() => setShowCreateForm((v) => !v)}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-semibold text-xs transition"
              >
                <UserPlus className="w-3.5 h-3.5" />
                {showCreateForm ? "Close Form" : "Create Account"}
              </button>
            )}
            <button
              type="button"
              onClick={() => void (tab === "users" ? loadUsers() : loadAudit())}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-white/[0.1] bg-white/[0.04] hover:bg-white/[0.08] text-xs text-slate-200"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </button>
          </div>
        </div>

        {error && (
          <div className="p-3.5 rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-300 text-xs flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {feedback && (
          <div className="p-3.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-200 text-xs flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{feedback}</span>
          </div>
        )}

        {tab === "users" && showCreateForm && (
          <Card className="border-emerald-500/25 bg-emerald-950/10">
            <CardHeader className="px-6 py-4 border-b border-white/[0.06]">
              <h2 className="text-sm font-semibold text-white">
                Create Platform Account (Administrator Only)
              </h2>
              <p className="text-xs text-slate-400">
                Provision Scout, Analyst, Read-only, or co-Administrator accounts directly
              </p>
            </CardHeader>
            <CardBody className="p-6">
              <form
                onSubmit={handleCreateUser}
                className="grid grid-cols-1 md:grid-cols-3 gap-4"
              >
                <div>
                  <label className="block text-xs text-slate-300 mb-1">Full Name</label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                    placeholder="Rahul Dravid"
                    className="w-full rounded-xl border border-white/[0.1] bg-[#0B1220] px-3 py-2 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-300 mb-1">Email</label>
                  <input
                    type="email"
                    required
                    value={newEmail}
                    onChange={(e) => setNewEmail(e.target.value)}
                    placeholder="scout@franchise.com"
                    className="w-full rounded-xl border border-white/[0.1] bg-[#0B1220] px-3 py-2 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-300 mb-1">Assigned Role</label>
                  <select
                    value={newRole}
                    onChange={(e) => setNewRole(e.target.value as UserRole)}
                    className="w-full rounded-xl border border-white/[0.1] bg-[#0B1220] px-3 py-2 text-xs text-white"
                  >
                    {ROLE_OPTIONS.map((r) => (
                      <option key={r.value} value={r.value}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs text-slate-300 mb-1">
                    Password (10+ chars, upper/lower/digit/symbol)
                  </label>
                  <input
                    type="password"
                    required
                    minLength={10}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className="w-full rounded-xl border border-white/[0.1] bg-[#0B1220] px-3 py-2 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-300 mb-1">Confirm Password</label>
                  <input
                    type="password"
                    required
                    minLength={10}
                    value={newConfirmPassword}
                    onChange={(e) => setNewConfirmPassword(e.target.value)}
                    className="w-full rounded-xl border border-white/[0.1] bg-[#0B1220] px-3 py-2 text-xs text-white"
                  />
                </div>
                <div className="flex items-end justify-between gap-3">
                  <label className="flex items-center gap-2 text-xs text-slate-300 py-2">
                    <input
                      type="checkbox"
                      checked={newIsActive}
                      onChange={(e) => setNewIsActive(e.target.checked)}
                      className="rounded border-white/20 bg-[#0B1220]"
                    />
                    Active immediately
                  </label>
                  <button
                    type="submit"
                    disabled={creating}
                    className="px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 disabled:bg-slate-700 text-slate-950 font-semibold text-xs transition"
                  >
                    {creating ? "Creating..." : "Provision Account"}
                  </button>
                </div>
              </form>
            </CardBody>
          </Card>
        )}

        {tab === "users" && (
          <Card>
            <CardHeader className="px-6 py-4 border-b border-white/[0.06] flex flex-col md:flex-row md:items-center md:justify-between gap-3">
              <div className="flex items-center gap-2">
                <Shield className="w-4 h-4 text-emerald-400" />
                <div>
                  <h2 className="text-sm font-semibold text-white">
                    Platform Accounts ({users.length})
                  </h2>
                  <p className="text-xs text-slate-400">
                    Self-demotion and removing the last active Administrator are blocked server-side
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search name or email..."
                    className="pl-8 pr-3 py-1.5 rounded-xl border border-white/[0.08] bg-[#0B1220] text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
                  />
                </div>
                <select
                  value={roleFilter}
                  onChange={(e) => setRoleFilter(e.target.value)}
                  className="rounded-xl border border-white/[0.08] bg-[#0B1220] px-3 py-1.5 text-xs text-white"
                >
                  <option value="">All Roles</option>
                  {ROLE_OPTIONS.map((r) => (
                    <option key={r.value} value={r.value}>
                      {r.label}
                    </option>
                  ))}
                </select>
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="rounded-xl border border-white/[0.08] bg-[#0B1220] px-3 py-1.5 text-xs text-white"
                >
                  <option value="">All Statuses</option>
                  <option value="true">Active</option>
                  <option value="false">Inactive</option>
                </select>
              </div>
            </CardHeader>

            <CardBody className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-white/[0.06] text-[11px] uppercase tracking-wider text-slate-400">
                      <th className="py-3 px-4">User</th>
                      <th className="py-3 px-4">Role</th>
                      <th className="py-3 px-4">Status</th>
                      <th className="py-3 px-4">Created</th>
                      <th className="py-3 px-4">Last Login</th>
                      <th className="py-3 px-4 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.04] text-xs">
                    {users.map((u) => {
                      const isSelf = currentUser?.id === u.id;
                      const isBusy = busyUserId === u.id;
                      return (
                        <tr key={u.id} className="hover:bg-white/[0.02]">
                          <td className="py-3 px-4">
                            <div className="font-semibold text-white">
                              {u.full_name} {isSelf && <span className="text-[10px] text-emerald-400">(You)</span>}
                            </div>
                            <div className="text-[11px] text-slate-400 font-mono">{u.email}</div>
                          </td>
                          <td className="py-3 px-4">
                            <select
                              disabled={isSelf || isBusy}
                              value={u.role}
                              onChange={(e) =>
                                void handleRoleChange(u, e.target.value as UserRole)
                              }
                              className="rounded-lg border border-white/[0.1] bg-[#0B1220] px-2.5 py-1 text-xs text-white disabled:opacity-50"
                            >
                              {ROLE_OPTIONS.map((opt) => (
                                <option key={opt.value} value={opt.value}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td className="py-3 px-4">
                            <Badge variant={u.is_active ? "active" : "planned"}>
                              {u.is_active ? "Active" : "Inactive"}
                            </Badge>
                          </td>
                          <td className="py-3 px-4 text-slate-400">
                            {new Date(u.created_at).toLocaleDateString()}
                          </td>
                          <td className="py-3 px-4 text-slate-400">
                            {u.last_login_at
                              ? new Date(u.last_login_at).toLocaleString()
                              : "Never"}
                          </td>
                          <td className="py-3 px-4 text-right">
                            <button
                              type="button"
                              disabled={isSelf || isBusy}
                              onClick={() => void handleToggleStatus(u)}
                              className={`px-3 py-1 rounded-lg border text-xs font-medium disabled:opacity-40 transition ${
                                u.is_active
                                  ? "border-rose-500/30 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20"
                                  : "border-emerald-500/30 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20"
                              }`}
                            >
                              {u.is_active ? "Deactivate" : "Activate"}
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                    {!loading && users.length === 0 && (
                      <tr>
                        <td colSpan={6} className="py-8 text-center text-slate-400">
                          No matching user accounts found.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </CardBody>
          </Card>
        )}

        {tab === "audit" && (
          <Card>
            <CardHeader className="px-6 py-4 border-b border-white/[0.06] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-white">
                  Security Audit Trail ({auditLogs.length})
                </h2>
                <p className="text-xs text-slate-400">
                  Sanitized logs excluding passwords, hashes, tokens, and session cookies
                </p>
              </div>
              <input
                type="text"
                value={auditActionFilter}
                onChange={(e) => setAuditActionFilter(e.target.value)}
                placeholder="Filter action (e.g. auth.login)..."
                className="rounded-xl border border-white/[0.08] bg-[#0B1220] px-3 py-1.5 text-xs text-white placeholder:text-slate-500"
              />
            </CardHeader>
            <CardBody className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-white/[0.06] text-[11px] uppercase tracking-wider text-slate-400">
                      <th className="py-3 px-4">Timestamp</th>
                      <th className="py-3 px-4">Action</th>
                      <th className="py-3 px-4">Outcome</th>
                      <th className="py-3 px-4">Actor</th>
                      <th className="py-3 px-4">Target</th>
                      <th className="py-3 px-4">IP</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.04] text-xs">
                    {auditLogs.map((log) => (
                      <tr key={log.id} className="hover:bg-white/[0.02]">
                        <td className="py-3 px-4 text-slate-400 whitespace-nowrap">
                          {new Date(log.created_at).toLocaleString()}
                        </td>
                        <td className="py-3 px-4 font-mono text-white">{log.action}</td>
                        <td className="py-3 px-4">
                          <Badge
                            variant={
                              log.outcome === "success"
                                ? "active"
                                : log.outcome === "denied"
                                ? "beta"
                                : "planned"
                            }
                          >
                            {log.outcome}
                          </Badge>
                        </td>
                        <td className="py-3 px-4 text-slate-300">
                          {log.actor_email ?? "anonymous"}{" "}
                          {log.actor_role && (
                            <span className="text-[10px] text-slate-500">
                              ({log.actor_role})
                            </span>
                          )}
                        </td>
                        <td className="py-3 px-4 text-slate-300 font-mono text-[11px]">
                          {log.target_type ? `${log.target_type}:${log.target_id ?? ""}` : "—"}
                        </td>
                        <td className="py-3 px-4 text-slate-400 font-mono">
                          {log.ip_address ?? "—"}
                        </td>
                      </tr>
                    ))}
                    {!loading && auditLogs.length === 0 && (
                      <tr>
                        <td colSpan={6} className="py-8 text-center text-slate-400">
                          No audit log entries match this filter.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </CardBody>
          </Card>
        )}
      </div>
    </div>
  );
}

