"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Database,
  ExternalLink,
  FileCheck2,
  GitBranch,
  History,
  Layers,
  Lock,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Users,
  XCircle,
} from "lucide-react";

import { Header } from "@/components/dashboard/Header";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { useAuth } from "@/context/AuthContext";
import {
  getDataCentreOverview,
  getDataSources,
  getFranchises,
  getImportRuns,
  getSeasonCoverage,
  getValidationSummary,
  triggerCricsheetImport,
} from "@/lib/dataCentreApi";
import type {
  DataCentreOverview,
  DataImportRunItem,
  DataSourceItem,
  FranchiseItem,
  SeasonCoverageItem,
  ValidationSummaryResponse,
} from "@/types/dataCentre";

type ActiveTab = "coverage" | "sources" | "quality";
type ChartMetric = "matches" | "deliveries";

function formatNumber(n: number | undefined | null): string {
  if (n === undefined || n === null) return "0";
  return n.toLocaleString("en-US");
}

function formatDateTime(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusBadgeVariant(status: string): "active" | "beta" | "coming-soon" | "planned" {
  const s = status.toLowerCase();
  if (s === "completed") return "active";
  if (s === "dry_run" || s === "running") return "coming-soon";
  if (s.includes("warning") || s.includes("error")) return "beta";
  return "planned";
}

function gradeBadgeClasses(grade: string): string {
  switch (grade) {
    case "A":
      return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
    case "B":
      return "bg-lime-500/15 text-lime-300 border-lime-500/30";
    case "C":
      return "bg-amber-500/15 text-amber-300 border-amber-500/30";
    default:
      return "bg-rose-500/15 text-rose-300 border-rose-500/30";
  }
}

export default function DataCentrePage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [overview, setOverview] = useState<DataCentreOverview | null>(null);
  const [sources, setSources] = useState<DataSourceItem[]>([]);
  const [coverage, setCoverage] = useState<SeasonCoverageItem[]>([]);
  const [imports, setImports] = useState<DataImportRunItem[]>([]);
  const [validation, setValidation] = useState<ValidationSummaryResponse | null>(null);
  const [franchises, setFranchises] = useState<FranchiseItem[]>([]);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<ActiveTab>("coverage");
  const [chartMetric, setChartMetric] = useState<ChartMetric>("matches");
  const [seasonSearch, setSeasonSearch] = useState<string>("");

  // Admin import control state
  const [showAdminPanel, setShowAdminPanel] = useState<boolean>(false);
  const [adminConfirmed, setAdminConfirmed] = useState<boolean>(false);
  const [dryRunMode, setDryRunMode] = useState<boolean>(true);
  const [importLimit, setImportLimit] = useState<string>("25");
  const [importBusy, setImportBusy] = useState<boolean>(false);
  const [importResult, setImportResult] = useState<DataImportRunItem | null>(null);
  const [importError, setImportError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, srcs, cov, imp, val, fr] = await Promise.all([
        getDataCentreOverview(),
        getDataSources(),
        getSeasonCoverage(),
        getImportRuns(1, 25),
        getValidationSummary(),
        getFranchises(),
      ]);
      setOverview(ov);
      setSources(srcs);
      setCoverage(cov);
      setImports(imp.items);
      setValidation(val);
      setFranchises(fr.items);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load Data Centre telemetry from FastAPI backend."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const filteredCoverage = useMemo(() => {
    const q = seasonSearch.trim().toLowerCase();
    const list = q
      ? coverage.filter(
          (row) =>
            row.season.toLowerCase().includes(q) ||
            row.competition.toLowerCase().includes(q)
        )
      : coverage;
    return list;
  }, [coverage, seasonSearch]);

  const chartSeries = useMemo(() => {
    // Chronological order left-to-right for the bar chart
    return [...coverage].sort((a, b) => a.season.localeCompare(b.season));
  }, [coverage]);

  const maxChartVal = useMemo(() => {
    if (chartSeries.length === 0) return 1;
    return Math.max(
      1,
      ...chartSeries.map((c) =>
        chartMetric === "matches" ? c.matches : c.deliveries
      )
    );
  }, [chartSeries, chartMetric]);

  const handleRunImport = async (e: React.FormEvent) => {
    e.preventDefault();
    setImportError(null);
    setImportResult(null);
    if (!adminConfirmed) {
      setImportError(
        "Admin confirmation checkbox must be checked before triggering ingestion."
      );
      return;
    }

    const parsedLimit =
      importLimit.trim() === "" ? undefined : Number(importLimit.trim());
    if (
      parsedLimit !== undefined &&
      (!Number.isInteger(parsedLimit) || parsedLimit < 1 || parsedLimit > 2000)
    ) {
      setImportError("Batch limit must be an integer between 1 and 2000 (or blank for all).");
      return;
    }

    setImportBusy(true);
    try {
      const res = await triggerCricsheetImport({
        confirmAdminAction: true,
        dryRun: dryRunMode,
        limit: parsedLimit,
      });
      setImportResult(res);
      if (!dryRunMode) {
        await loadAll();
      }
    } catch (err) {
      setImportError(
        err instanceof Error ? err.message : "Failed to run Cricsheet import"
      );
    } finally {
      setImportBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col">
      <Header
        title="Data Centre"
        subtitle="Historical IPL & T20 Data Foundation · Sources, Coverage, Ingestion Audit & Integrity"
      />

      <div className="p-6 lg:p-8 space-y-6 max-w-[1440px] w-full mx-auto">
        {/* Top Action & Status Bar */}
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs font-medium">
              <Database className="w-3.5 h-3.5" />
              {overview?.dataset_scope ?? "Historical IPL & T20 Cricket Foundation"}
            </span>
            {overview && (
              <span
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold ${gradeBadgeClasses(
                  overview.health_grade
                )}`}
              >
                <ShieldCheck className="w-3.5 h-3.5" />
                Health Score: {overview.health_score.toFixed(1)} / 100 (Grade{" "}
                {overview.health_grade})
              </span>
            )}
            {overview?.earliest_match_date && overview?.latest_match_date && (
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white/[0.04] border border-white/[0.08] text-slate-300 text-xs">
                Coverage Span: {overview.earliest_match_date} →{" "}
                {overview.latest_match_date}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => void loadAll()}
              disabled={loading}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-white/[0.1] bg-white/[0.04] hover:bg-white/[0.08] text-slate-200 text-xs font-medium transition disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh Audit
            </button>
            {isAdmin && (
              <button
                type="button"
                onClick={() => setShowAdminPanel((v) => !v)}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-amber-500/30 bg-amber-500/10 hover:bg-amber-500/20 text-amber-300 text-xs font-medium transition"
              >
                <Lock className="w-3.5 h-3.5" />
                {showAdminPanel ? "Hide Admin Controls" : "Admin Import Controls"}
              </button>
            )}
          </div>
        </div>

        {/* Admin Ingestion Panel */}
        {isAdmin && showAdminPanel && (
          <Card className="border-amber-500/25 bg-amber-950/10">
            <CardHeader className="px-6 py-4 border-b border-white/[0.06] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <Lock className="w-4 h-4 text-amber-400" />
                <div>
                  <h2 className="text-sm font-semibold text-white">
                    Admin Ingestion Control — Cricsheet IPL JSON
                  </h2>
                  <p className="text-xs text-slate-400">
                    Repeatable, duplicate-safe ingestion from verified local raw archive
                    (`data/raw/cricsheet/ipl_json.zip`). Requires explicit confirmation.
                  </p>
                </div>
              </div>
              <Badge variant="beta">Administrator Role Enforced</Badge>
            </CardHeader>
            <CardBody className="p-6">
              <form
                onSubmit={handleRunImport}
                className="grid grid-cols-1 md:grid-cols-4 gap-4 items-end"
              >
                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1.5">
                    Execution Mode
                  </label>
                  <select
                    value={dryRunMode ? "dry_run" : "commit"}
                    onChange={(e) => setDryRunMode(e.target.value === "dry_run")}
                    className="w-full rounded-xl border border-white/[0.1] bg-[#0B1220] px-3 py-2 text-xs text-white focus:outline-none focus:border-emerald-400"
                  >
                    <option value="dry_run">Dry Run (Validate &amp; Simulate Only)</option>
                    <option value="commit">Commit New Matches to PostgreSQL</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-slate-300 mb-1.5">
                    Match File Limit (optional)
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={2000}
                    placeholder="All files (blank)"
                    value={importLimit}
                    onChange={(e) => setImportLimit(e.target.value)}
                    className="w-full rounded-xl border border-white/[0.1] bg-[#0B1220] px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
                  />
                </div>

                <label className="flex items-center gap-2.5 text-xs text-slate-300 cursor-pointer py-2">
                  <input
                    type="checkbox"
                    checked={adminConfirmed}
                    onChange={(e) => setAdminConfirmed(e.target.checked)}
                    className="rounded border-white/20 bg-[#0B1220] text-emerald-500 focus:ring-emerald-500"
                  />
                  Confirm authorized admin import action
                </label>

                <button
                  type="submit"
                  disabled={importBusy || !adminConfirmed}
                  className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 disabled:bg-slate-700 disabled:text-slate-400 text-slate-950 font-semibold text-xs transition"
                >
                  <Play className="w-3.5 h-3.5" />
                  {importBusy
                    ? "Running..."
                    : dryRunMode
                    ? "Run Validation Dry-Run"
                    : "Execute Ingestion"}
                </button>
              </form>

              {importError && (
                <div className="mt-4 p-3 rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-300 text-xs flex items-center gap-2">
                  <XCircle className="w-4 h-4 shrink-0" />
                  <span>{importError}</span>
                </div>
              )}

              {importResult && (
                <div className="mt-4 p-3.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-200 text-xs flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                    <span>
                      Batch <strong>{importResult.batch_id}</strong> ({importResult.status}) —{" "}
                      {importResult.matches_processed} scanned ·{" "}
                      {importResult.matches_inserted} inserted ·{" "}
                      {importResult.matches_skipped} skipped (deduplicated) ·{" "}
                      {formatNumber(importResult.deliveries_inserted)} deliveries ·{" "}
                      {importResult.records_failed} failed
                    </span>
                  </div>
                </div>
              )}
            </CardBody>
          </Card>
        )}

        {/* Global Error State */}
        {error && (
          <Card className="border-rose-500/30 bg-rose-950/20">
            <CardBody className="p-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div className="flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
                <div>
                  <h3 className="text-sm font-semibold text-white">
                    Unable to Load Data Centre Telemetry
                  </h3>
                  <p className="text-xs text-rose-300 mt-1">{error}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => void loadAll()}
                className="px-4 py-2 rounded-xl bg-rose-500/20 hover:bg-rose-500/30 text-rose-200 text-xs font-medium border border-rose-500/30 shrink-0"
              >
                Retry Connection
              </button>
            </CardBody>
          </Card>
        )}

        {/* Loading Skeleton */}
        {loading && !overview && (
          <div className="space-y-6 animate-pulse">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
              {Array.from({ length: 6 }).map((_, i) => (
                <div
                  key={i}
                  className="h-28 rounded-2xl border border-white/[0.06] bg-white/[0.03]"
                />
              ))}
            </div>
            <div className="h-80 rounded-2xl border border-white/[0.06] bg-white/[0.03]" />
          </div>
        )}

        {/* Main Telemetry Content */}
        {overview && (
          <>
            {/* 6-Card KPI Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
              <Card>
                <CardBody className="p-4">
                  <div className="flex items-center justify-between text-xs text-slate-400 mb-2">
                    <span>Historical Matches</span>
                    <BarChart3 className="w-4 h-4 text-emerald-400" />
                  </div>
                  <p className="text-2xl font-bold text-white tracking-tight">
                    {formatNumber(overview.counts.matches)}
                  </p>
                  <p className="text-[11px] text-slate-400 mt-1">
                    {formatNumber(overview.counts.innings)} innings recorded
                  </p>
                </CardBody>
              </Card>

              <Card>
                <CardBody className="p-4">
                  <div className="flex items-center justify-between text-xs text-slate-400 mb-2">
                    <span>Ball-by-Ball Deliveries</span>
                    <Layers className="w-4 h-4 text-lime-400" />
                  </div>
                  <p className="text-2xl font-bold text-white tracking-tight">
                    {formatNumber(overview.counts.deliveries)}
                  </p>
                  <p className="text-[11px] text-slate-400 mt-1">
                    {formatNumber(overview.counts.player_matchups)} batter-bowler pairs
                  </p>
                </CardBody>
              </Card>

              <Card>
                <CardBody className="p-4">
                  <div className="flex items-center justify-between text-xs text-slate-400 mb-2">
                    <span>Canonical Players</span>
                    <Users className="w-4 h-4 text-sky-400" />
                  </div>
                  <p className="text-2xl font-bold text-white tracking-tight">
                    {formatNumber(overview.counts.players)}
                  </p>
                  <p className="text-[11px] text-slate-400 mt-1">
                    {formatNumber(overview.counts.players_with_cricsheet_id)} Cricsheet IDs
                  </p>
                </CardBody>
              </Card>

              <Card>
                <CardBody className="p-4">
                  <div className="flex items-center justify-between text-xs text-slate-400 mb-2">
                    <span>Seasons &amp; Venues</span>
                    <GitBranch className="w-4 h-4 text-amber-400" />
                  </div>
                  <p className="text-2xl font-bold text-white tracking-tight">
                    {overview.counts.seasons}
                  </p>
                  <p className="text-[11px] text-slate-400 mt-1">
                    {overview.counts.competitions} comp · {overview.counts.venues} venues
                  </p>
                </CardBody>
              </Card>

              <Card>
                <CardBody className="p-4">
                  <div className="flex items-center justify-between text-xs text-slate-400 mb-2">
                    <span>Franchises &amp; Squads</span>
                    <FileCheck2 className="w-4 h-4 text-violet-400" />
                  </div>
                  <p className="text-2xl font-bold text-white tracking-tight">
                    {overview.counts.franchises}
                  </p>
                  <p className="text-[11px] text-slate-400 mt-1">
                    {overview.counts.teams} teams · {formatNumber(overview.counts.squad_memberships)} rosters
                  </p>
                </CardBody>
              </Card>

              <Card>
                <CardBody className="p-4">
                  <div className="flex items-center justify-between text-xs text-slate-400 mb-2">
                    <span>Core Completeness</span>
                    <ShieldAlert className="w-4 h-4 text-emerald-400" />
                  </div>
                  <p className="text-2xl font-bold text-white tracking-tight">
                    {overview.core_completeness_pct.toFixed(1)}%
                  </p>
                  <p className="text-[11px] text-slate-400 mt-1">
                    {overview.integrity_issues_count} FK orphans · {overview.consistency_issues_count} flags
                  </p>
                </CardBody>
              </Card>
            </div>

            {/* Section Tabs */}
            <div className="flex flex-wrap items-center gap-2 border-b border-white/[0.08] pb-3">
              <button
                type="button"
                onClick={() => setActiveTab("coverage")}
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition ${
                  activeTab === "coverage"
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                    : "text-slate-400 hover:text-white hover:bg-white/[0.04]"
                }`}
              >
                <BarChart3 className="w-3.5 h-3.5" />
                Season Coverage &amp; Franchises ({coverage.length})
              </button>

              <button
                type="button"
                onClick={() => setActiveTab("sources")}
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition ${
                  activeTab === "sources"
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                    : "text-slate-400 hover:text-white hover:bg-white/[0.04]"
                }`}
              >
                <History className="w-3.5 h-3.5" />
                Authorized Sources &amp; Imports ({imports.length})
              </button>

              <button
                type="button"
                onClick={() => setActiveTab("quality")}
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition ${
                  activeTab === "quality"
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                    : "text-slate-400 hover:text-white hover:bg-white/[0.04]"
                }`}
              >
                <ShieldCheck className="w-3.5 h-3.5" />
                Validation, Warnings &amp; Duplicates (
                {overview.consistency_issues_count + overview.duplicate_players_count})
              </button>
            </div>

            {/* TAB 1: COVERAGE & FRANCHISES */}
            {activeTab === "coverage" && (
              <div className="space-y-6">
                {/* Bar Chart */}
                <Card>
                  <CardHeader className="px-6 py-4 border-b border-white/[0.06] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                    <div>
                      <h2 className="text-sm font-semibold text-white">
                        IPL Historical Ingestion Volume by Season
                      </h2>
                      <p className="text-xs text-slate-400 mt-0.5">
                        Verified match &amp; ball-by-ball coverage across all ingested seasons
                      </p>
                    </div>
                    <div className="inline-flex rounded-xl border border-white/[0.08] bg-[#0B1220] p-1">
                      <button
                        type="button"
                        onClick={() => setChartMetric("matches")}
                        className={`px-3 py-1 rounded-lg text-xs font-medium transition ${
                          chartMetric === "matches"
                            ? "bg-emerald-500 text-slate-950 font-semibold"
                            : "text-slate-400 hover:text-white"
                        }`}
                      >
                        Matches
                      </button>
                      <button
                        type="button"
                        onClick={() => setChartMetric("deliveries")}
                        className={`px-3 py-1 rounded-lg text-xs font-medium transition ${
                          chartMetric === "deliveries"
                            ? "bg-emerald-500 text-slate-950 font-semibold"
                            : "text-slate-400 hover:text-white"
                        }`}
                      >
                        Deliveries
                      </button>
                    </div>
                  </CardHeader>
                  <CardBody className="p-6">
                    {chartSeries.length === 0 ? (
                      <div className="py-10 text-center text-xs text-slate-400">
                        No season coverage records ingested yet.
                      </div>
                    ) : (
                      <div className="overflow-x-auto pb-2">
                        <div className="min-w-[680px] h-52 flex items-end gap-2 pt-6">
                          {chartSeries.map((s) => {
                            const val =
                              chartMetric === "matches" ? s.matches : s.deliveries;
                            const pct = Math.max(4, Math.round((val / maxChartVal) * 100));
                            return (
                              <div
                                key={s.season}
                                className="flex-1 flex flex-col items-center group"
                              >
                                <span className="text-[10px] text-slate-400 mb-1 opacity-80 group-hover:text-emerald-300 transition">
                                  {chartMetric === "matches"
                                    ? val
                                    : `${(val / 1000).toFixed(1)}k`}
                                </span>
                                <div className="w-full flex items-end justify-center h-36 bg-white/[0.02] rounded-t-md px-0.5">
                                  <div
                                    style={{ height: `${pct}%` }}
                                    title={`${s.season}: ${formatNumber(s.matches)} matches, ${formatNumber(
                                      s.deliveries
                                    )} deliveries`}
                                    className="w-full max-w-[26px] rounded-t-md bg-gradient-to-t from-emerald-600/80 to-lime-400/90 group-hover:to-lime-300 transition-all"
                                  />
                                </div>
                                <span className="text-[10px] text-slate-400 mt-1.5 font-mono truncate max-w-full">
                                  {s.season}
                                </span>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </CardBody>
                </Card>

                {/* Season Table & Franchises Split */}
                <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
                  <Card className="xl:col-span-2">
                    <CardHeader className="px-6 py-4 border-b border-white/[0.06] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                      <div>
                        <h3 className="text-sm font-semibold text-white">
                          Season Coverage Breakdown
                        </h3>
                        <p className="text-xs text-slate-400">
                          Exact match, innings, delivery, and player scorecard totals
                        </p>
                      </div>
                      <div className="relative">
                        <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                        <input
                          type="text"
                          value={seasonSearch}
                          onChange={(e) => setSeasonSearch(e.target.value)}
                          placeholder="Filter season..."
                          className="pl-8 pr-3 py-1.5 rounded-xl border border-white/[0.08] bg-[#0B1220] text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-emerald-400"
                        />
                      </div>
                    </CardHeader>
                    <CardBody className="p-0">
                      {filteredCoverage.length === 0 ? (
                        <div className="p-8 text-center text-xs text-slate-400">
                          No matching seasons found.
                        </div>
                      ) : (
                        <div className="overflow-x-auto">
                          <table className="w-full text-left border-collapse">
                            <thead>
                              <tr className="border-b border-white/[0.06] text-[11px] uppercase tracking-wider text-slate-400">
                                <th className="py-3 px-4">Season</th>
                                <th className="py-3 px-4">Date Span</th>
                                <th className="py-3 px-4 text-right">Matches</th>
                                <th className="py-3 px-4 text-right">Innings</th>
                                <th className="py-3 px-4 text-right">Deliveries</th>
                                <th className="py-3 px-4 text-right">Teams</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-white/[0.04] text-xs">
                              {filteredCoverage.map((row) => (
                                <tr
                                  key={row.season}
                                  className="hover:bg-white/[0.02] transition"
                                >
                                  <td className="py-3 px-4 font-semibold text-white">
                                    {row.season}
                                    <span className="ml-2 text-[10px] text-slate-400 font-normal">
                                      {row.competition}
                                    </span>
                                  </td>
                                  <td className="py-3 px-4 text-slate-400 font-mono text-[11px]">
                                    {row.start_date ?? "—"} → {row.end_date ?? "—"}
                                  </td>
                                  <td className="py-3 px-4 text-right text-slate-200 font-medium">
                                    {formatNumber(row.matches)}
                                  </td>
                                  <td className="py-3 px-4 text-right text-slate-300">
                                    {formatNumber(row.innings)}
                                  </td>
                                  <td className="py-3 px-4 text-right text-emerald-300 font-medium">
                                    {formatNumber(row.deliveries)}
                                  </td>
                                  <td className="py-3 px-4 text-right text-slate-300">
                                    {row.teams_active}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </CardBody>
                  </Card>

                  <Card>
                    <CardHeader className="px-6 py-4 border-b border-white/[0.06]">
                      <h3 className="text-sm font-semibold text-white">
                        Canonical Franchises ({franchises.length})
                      </h3>
                      <p className="text-xs text-slate-400">
                        Consolidated lineage across historical team rebrands
                      </p>
                    </CardHeader>
                    <CardBody className="p-0">
                      {franchises.length === 0 ? (
                        <div className="p-8 text-center text-xs text-slate-400">
                          No franchise records loaded.
                        </div>
                      ) : (
                        <div className="divide-y divide-white/[0.04] max-h-[540px] overflow-y-auto">
                          {franchises.map((f) => (
                            <div
                              key={f.id}
                              className="px-5 py-3 flex items-center justify-between gap-3 hover:bg-white/[0.02]"
                            >
                              <div className="min-w-0">
                                <div className="flex items-center gap-2">
                                  <span className="text-xs font-semibold text-white truncate">
                                    {f.canonical_name}
                                  </span>
                                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white/[0.06] text-slate-300">
                                    {f.short_name}
                                  </span>
                                </div>
                                <p className="text-[11px] text-slate-400 mt-0.5">
                                  {f.teams_count} identity{f.teams_count === 1 ? "" : "ies"} ·{" "}
                                  {f.is_active ? "Active" : "Defunct"}
                                </p>
                              </div>
                              <div className="text-right shrink-0">
                                <p className="text-xs font-semibold text-emerald-300">
                                  {f.total_wins}W / {f.total_matches}M
                                </p>
                                <p className="text-[10px] text-slate-400">
                                  {f.total_matches > 0
                                    ? `${((f.total_wins / f.total_matches) * 100).toFixed(1)}% win`
                                    : "0 matches"}
                                </p>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </CardBody>
                  </Card>
                </div>
              </div>
            )}

            {/* TAB 2: SOURCES & IMPORT RUNS */}
            {activeTab === "sources" && (
              <div className="space-y-6">
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  {sources.length === 0 ? (
                    <Card className="lg:col-span-2">
                      <CardBody className="p-8 text-center text-xs text-slate-400">
                        No registered external data sources found.
                      </CardBody>
                    </Card>
                  ) : (
                    sources.map((src) => (
                      <Card key={src.id}>
                        <CardBody className="p-5 space-y-3">
                          <div className="flex items-start justify-between gap-3">
                            <div>
                              <div className="flex items-center gap-2">
                                <h3 className="text-sm font-semibold text-white">
                                  {src.name}
                                </h3>
                                <Badge variant={src.is_active ? "active" : "planned"}>
                                  {src.is_active ? "Authorized" : "Inactive"}
                                </Badge>
                              </div>
                              <p className="text-xs text-slate-400 font-mono mt-0.5">
                                code: {src.code} · format: {src.source_type}
                              </p>
                            </div>
                            <span className="px-2.5 py-1 rounded-lg bg-lime-500/10 border border-lime-500/20 text-lime-300 text-[11px] font-medium shrink-0">
                              {src.license_name}
                            </span>
                          </div>

                          {src.description && (
                            <p className="text-xs text-slate-300 leading-relaxed">
                              {src.description}
                            </p>
                          )}

                          {src.attribution_text && (
                            <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06] text-[11px] text-slate-300">
                              <span className="text-slate-400 font-semibold block mb-0.5">
                                Attribution Requirement:
                              </span>
                              {src.attribution_text}
                            </div>
                          )}

                          <div className="flex flex-wrap items-center gap-4 pt-1 text-xs">
                            {src.url && (
                              <a
                                href={src.url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 text-emerald-400 hover:text-emerald-300"
                              >
                                Dataset URL <ExternalLink className="w-3 h-3" />
                              </a>
                            )}
                            {src.license_url && (
                              <a
                                href={src.license_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 text-sky-400 hover:text-sky-300"
                              >
                                License Terms <ExternalLink className="w-3 h-3" />
                              </a>
                            )}
                          </div>
                        </CardBody>
                      </Card>
                    ))
                  )}
                </div>

                {/* Import Runs Audit Table */}
                <Card>
                  <CardHeader className="px-6 py-4 border-b border-white/[0.06]">
                    <h3 className="text-sm font-semibold text-white">
                      Ingestion &amp; Provenance Run History
                    </h3>
                    <p className="text-xs text-slate-400">
                      Every batch execution, SHA-256 checksum, skipped duplicate count, and warning log
                    </p>
                  </CardHeader>
                  <CardBody className="p-0">
                    {imports.length === 0 ? (
                      <div className="p-8 text-center text-xs text-slate-400">
                        No import runs recorded yet.
                      </div>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full text-left border-collapse">
                          <thead>
                            <tr className="border-b border-white/[0.06] text-[11px] uppercase tracking-wider text-slate-400">
                              <th className="py-3 px-4">Batch ID</th>
                              <th className="py-3 px-4">Status</th>
                              <th className="py-3 px-4 text-right">Processed</th>
                              <th className="py-3 px-4 text-right">Inserted</th>
                              <th className="py-3 px-4 text-right">Skipped</th>
                              <th className="py-3 px-4 text-right">Deliveries</th>
                              <th className="py-3 px-4 text-right">Warnings</th>
                              <th className="py-3 px-4">Trigger</th>
                              <th className="py-3 px-4">Completed</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-white/[0.04] text-xs">
                            {imports.map((run) => (
                              <tr
                                key={run.batch_id}
                                className="hover:bg-white/[0.02] transition"
                              >
                                <td className="py-3 px-4 font-mono text-white">
                                  <div>{run.batch_id}</div>
                                  {run.raw_checksum && (
                                    <div className="text-[10px] text-slate-500">
                                      sha256: {run.raw_checksum.slice(0, 14)}…
                                    </div>
                                  )}
                                </td>
                                <td className="py-3 px-4">
                                  <Badge variant={statusBadgeVariant(run.status)}>
                                    {run.status}
                                  </Badge>
                                </td>
                                <td className="py-3 px-4 text-right text-slate-200">
                                  {formatNumber(run.matches_processed)}
                                </td>
                                <td className="py-3 px-4 text-right text-emerald-300 font-medium">
                                  {formatNumber(run.matches_inserted)}
                                </td>
                                <td className="py-3 px-4 text-right text-slate-400">
                                  {formatNumber(run.matches_skipped)}
                                </td>
                                <td className="py-3 px-4 text-right text-slate-200">
                                  {formatNumber(run.deliveries_inserted)}
                                </td>
                                <td className="py-3 px-4 text-right text-amber-300">
                                  {run.warnings_count}
                                </td>
                                <td className="py-3 px-4 text-slate-300">
                                  {run.triggered_by}
                                </td>
                                <td className="py-3 px-4 text-slate-400 whitespace-nowrap">
                                  {formatDateTime(run.completed_at ?? run.started_at)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </CardBody>
                </Card>
              </div>
            )}

            {/* TAB 3: QUALITY, WARNINGS & DUPLICATES */}
            {activeTab === "quality" && validation && (
              <div className="space-y-6">
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  {/* Entity Completeness */}
                  <Card>
                    <CardHeader className="px-6 py-4 border-b border-white/[0.06]">
                      <h3 className="text-sm font-semibold text-white">
                        Entity Completeness Audit
                      </h3>
                      <p className="text-xs text-slate-400">
                        Missing optional biographical fields are reported transparently without synthetic backfill
                      </p>
                    </CardHeader>
                    <CardBody className="p-6 space-y-4">
                      {validation.completeness.map((item) => (
                        <div key={item.entity_name} className="space-y-1.5">
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-semibold text-white">
                              {item.entity_name}
                            </span>
                            <span className="text-slate-300 font-mono">
                              {formatNumber(item.complete_records)} /{" "}
                              {formatNumber(item.total_records)} (
                              {item.completeness_percentage.toFixed(1)}%)
                            </span>
                          </div>
                          <div className="h-2 rounded-full bg-white/[0.06] overflow-hidden">
                            <div
                              style={{
                                width: `${Math.min(100, item.completeness_percentage)}%`,
                              }}
                              className={`h-full rounded-full ${
                                item.completeness_percentage >= 90
                                  ? "bg-emerald-400"
                                  : item.completeness_percentage >= 50
                                  ? "bg-amber-400"
                                  : "bg-sky-400"
                              }`}
                            />
                          </div>
                          {item.missing_fields.length > 0 && (
                            <p className="text-[11px] text-slate-400">
                              Missing optional/metadata fields:{" "}
                              <span className="text-slate-300 font-mono">
                                {item.missing_fields.join(", ")}
                              </span>
                            </p>
                          )}
                        </div>
                      ))}
                    </CardBody>
                  </Card>

                  {/* Recommendations & Summary */}
                  <Card>
                    <CardHeader className="px-6 py-4 border-b border-white/[0.06]">
                      <h3 className="text-sm font-semibold text-white">
                        Governance &amp; Validation Signals
                      </h3>
                      <p className="text-xs text-slate-400">
                        Non-destructive rule checks across matches, overs, scores, identifiers, and FKs
                      </p>
                    </CardHeader>
                    <CardBody className="p-6 space-y-4">
                      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                        <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                          <p className="text-[11px] text-slate-400">Orphaned FKs</p>
                          <p className="text-lg font-bold text-white mt-0.5">
                            {validation.integrity_issues_count}
                          </p>
                        </div>
                        <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                          <p className="text-[11px] text-slate-400">Duplicate Matches</p>
                          <p className="text-lg font-bold text-white mt-0.5">
                            {validation.duplicate_matches_count}
                          </p>
                        </div>
                        <div className="p-3 rounded-xl bg-white/[0.03] border border-white/[0.06]">
                          <p className="text-[11px] text-slate-400">Outlier Innings</p>
                          <p className="text-lg font-bold text-amber-300 mt-0.5">
                            {validation.anomalies_count}
                          </p>
                        </div>
                      </div>

                      <div className="space-y-2">
                        <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
                          Audit Recommendations
                        </h4>
                        {validation.recommendations.length === 0 ? (
                          <p className="text-xs text-emerald-300">
                            All critical historical integrity checks passed with zero blocking issues.
                          </p>
                        ) : (
                          <ul className="space-y-2">
                            {validation.recommendations.map((rec, i) => (
                              <li
                                key={i}
                                className="flex items-start gap-2 text-xs text-slate-300 bg-white/[0.02] border border-white/[0.05] rounded-xl p-3"
                              >
                                <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                                <span>{rec}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </CardBody>
                  </Card>
                </div>

                {/* Rule Breakdown Table */}
                <Card>
                  <CardHeader className="px-6 py-4 border-b border-white/[0.06]">
                    <h3 className="text-sm font-semibold text-white">
                      Flagged Consistency Rules &amp; Exceptions
                    </h3>
                    <p className="text-xs text-slate-400">
                      Questionable historical records are surfaced below for review without silent mutation
                    </p>
                  </CardHeader>
                  <CardBody className="p-0">
                    {validation.rule_breakdown.length === 0 ? (
                      <div className="p-8 text-center text-xs text-emerald-300">
                        Zero logical, score, date, overs, or team consistency violations detected.
                      </div>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full text-left border-collapse">
                          <thead>
                            <tr className="border-b border-white/[0.06] text-[11px] uppercase tracking-wider text-slate-400">
                              <th className="py-3 px-4">Rule Code</th>
                              <th className="py-3 px-4">Entity</th>
                              <th className="py-3 px-4">Severity</th>
                              <th className="py-3 px-4 text-right">Count</th>
                              <th className="py-3 px-4">Sample Evidence</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-white/[0.04] text-xs">
                            {validation.rule_breakdown.map((r) => (
                              <tr key={`${r.rule_code}-${r.entity}`}>
                                <td className="py-3 px-4 font-mono text-white">
                                  {r.rule_code}
                                </td>
                                <td className="py-3 px-4 text-slate-300">{r.entity}</td>
                                <td className="py-3 px-4">
                                  <Badge
                                    variant={r.severity === "HIGH" ? "beta" : "coming-soon"}
                                  >
                                    {r.severity}
                                  </Badge>
                                </td>
                                <td className="py-3 px-4 text-right font-semibold text-amber-300">
                                  {r.count}
                                </td>
                                <td className="py-3 px-4 text-slate-300">
                                  {r.sample_description}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </CardBody>
                </Card>

                {/* Duplicate Player Candidates */}
                <Card>
                  <CardHeader className="px-6 py-4 border-b border-white/[0.06]">
                    <h3 className="text-sm font-semibold text-white">
                      Potential Duplicate Player Identities (Manual Review Queue)
                    </h3>
                    <p className="text-xs text-slate-400">
                      Detected pairs sharing name/bio similarity without auto-merging
                    </p>
                  </CardHeader>
                  <CardBody className="p-0">
                    {validation.duplicate_players_sample.length === 0 ? (
                      <div className="p-8 text-center text-xs text-emerald-300">
                        Zero unlinked duplicate player candidates detected.
                      </div>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full text-left border-collapse">
                          <thead>
                            <tr className="border-b border-white/[0.06] text-[11px] uppercase tracking-wider text-slate-400">
                              <th className="py-3 px-4">Player 1</th>
                              <th className="py-3 px-4">Player 2</th>
                              <th className="py-3 px-4 text-right">Similarity</th>
                              <th className="py-3 px-4">Matching Factors</th>
                              <th className="py-3 px-4">Recommendation</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-white/[0.04] text-xs">
                            {validation.duplicate_players_sample.map((d) => (
                              <tr key={`${d.player1_id}-${d.player2_id}`}>
                                <td className="py-3 px-4 text-white font-medium">
                                  {d.player1_name}{" "}
                                  <span className="text-slate-500 font-mono">
                                    #{d.player1_id}
                                  </span>
                                </td>
                                <td className="py-3 px-4 text-white font-medium">
                                  {d.player2_name}{" "}
                                  <span className="text-slate-500 font-mono">
                                    #{d.player2_id}
                                  </span>
                                </td>
                                <td className="py-3 px-4 text-right font-mono text-amber-300">
                                  {(d.similarity_score * 100).toFixed(0)}%
                                </td>
                                <td className="py-3 px-4 text-slate-300">
                                  {d.matching_fields.join(" · ")}
                                </td>
                                <td className="py-3 px-4 text-slate-400">
                                  {d.recommendation}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </CardBody>
                </Card>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

