"use client";

import React, { useState } from "react";
import {
  AlertOctagon,
  BookmarkPlus,
  CheckCircle2,
  GitCompare,
  Layers,
  Plus,
  RotateCcw,
  Settings,
  ShieldCheck,
  Trash2,
  Wrench,
  X,
} from "lucide-react";
import type {
  FieldConfigSaved,
  FielderMarker,
  FieldValidationResponse,
  PlatformConfig,
  StadiumCreatePayload,
  StadiumProfile,
  StrategyMode,
} from "@/types/stadium";

const STRATEGY_MODES: { value: StrategyMode; label: string }[] = [
  { value: "aggressive", label: "Aggressive" },
  { value: "defensive", label: "Defensive" },
  { value: "balanced", label: "Balanced" },
  { value: "boundary_protection", label: "Boundary Protection" },
  { value: "wicket_taking", label: "Wicket-Taking" },
];

export default function FieldControlsAndAdmin({
  stadium,
  stadiums,
  format,
  onChangeFormat,
  overNumber,
  onChangeOverNumber,
  inningsNumber,
  onChangeInningsNumber,
  currentScore,
  onChangeCurrentScore,
  wicketsLost,
  onChangeWicketsLost,
  targetScore,
  onChangeTargetScore,
  strategyMode,
  onChangeStrategyMode,
  validation,
  fielders,
  onFixIllegal,
  onResetAi,
  recentBalls,
  onLogBall,
  onClearBalls,
  savedConfigs,
  canWriteScouting,
  isAdmin,
  onSaveConfig,
  onLoadConfig,
  onDeleteConfig,
  compareConfigId,
  onToggleCompare,
  platformConfig,
  onUpdatePlatformConfig,
  onCreateStadium,
  onUpdateStadium,
}: {
  stadium: StadiumProfile | null;
  stadiums: StadiumProfile[];
  format: string;
  onChangeFormat: (fmt: string) => void;
  overNumber: number;
  onChangeOverNumber: (over: number) => void;
  inningsNumber: number;
  onChangeInningsNumber: (inn: number) => void;
  currentScore: number;
  onChangeCurrentScore: (s: number) => void;
  wicketsLost: number;
  onChangeWicketsLost: (w: number) => void;
  targetScore: number | null;
  onChangeTargetScore: (t: number | null) => void;
  strategyMode: StrategyMode;
  onChangeStrategyMode: (mode: StrategyMode) => void;
  validation: FieldValidationResponse | null;
  fielders: FielderMarker[];
  onFixIllegal: () => void;
  onResetAi: () => void;
  recentBalls: Array<{ runs: number; wicket: boolean }>;
  onLogBall: (runs: number, wicket: boolean) => void;
  onClearBalls: () => void;
  savedConfigs: FieldConfigSaved[];
  canWriteScouting: boolean;
  isAdmin: boolean;
  onSaveConfig: (name: string) => Promise<void>;
  onLoadConfig: (cfg: FieldConfigSaved) => void;
  onDeleteConfig: (id: number) => Promise<void>;
  compareConfigId: number | null;
  onToggleCompare: (cfg: FieldConfigSaved | null) => void;
  platformConfig: PlatformConfig | null;
  onUpdatePlatformConfig: (
    patch: Partial<
      Omit<
        PlatformConfig,
        "key" | "weather_api_key_configured" | "cricket_api_key_configured" | "updated_at"
      >
    >
  ) => Promise<void>;
  onCreateStadium: (payload: StadiumCreatePayload) => Promise<void>;
  onUpdateStadium: (
    stadiumId: number,
    patch: Partial<StadiumCreatePayload>
  ) => Promise<void>;
}) {
  const [saveName, setSaveName] = useState("");
  const [saving, setSaving] = useState(false);
  const [showSavedDrawer, setShowSavedDrawer] = useState(false);
  const [showAdminDrawer, setShowAdminDrawer] = useState(false);
  const [adminBoundaryForm, setAdminBoundaryForm] = useState({
    straight: "",
    squareOff: "",
    squareLeg: "",
    verified: false,
  });
  const [newStadium, setNewStadium] = useState({
    code: "",
    name: "",
    short_name: "",
    city: "",
    country: "",
    latitude: "19.0",
    longitude: "72.8",
    timezone: "UTC",
  });

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!saveName.trim()) return;
    setSaving(true);
    try {
      await onSaveConfig(saveName.trim());
      setSaveName("");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-3">
      {/* Match Context & Dynamic Mode Strip */}
      <div className="rounded-xl border border-slate-800/90 bg-[#0b1326]/95 p-3.5 shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {STRATEGY_MODES.map((m) => (
              <button
                key={m.value}
                type="button"
                onClick={() => onChangeStrategyMode(m.value)}
                className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold transition border ${
                  strategyMode === m.value
                    ? "border-cyan-400 bg-cyan-500/20 text-cyan-200 shadow-sm shadow-cyan-500/20"
                    : "border-slate-700/80 bg-slate-900 text-slate-300 hover:border-slate-500"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <button
              type="button"
              onClick={onResetAi}
              className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/40 bg-blue-950/60 px-2.5 py-1.5 text-xs font-medium text-blue-200 hover:bg-blue-900/60"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Reset to AI
            </button>
            <button
              type="button"
              onClick={() => setShowSavedDrawer((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-purple-500/40 bg-purple-950/50 px-2.5 py-1.5 text-xs font-medium text-purple-200 hover:bg-purple-900/50"
            >
              <Layers className="h-3.5 w-3.5" /> Saved ({savedConfigs.length})
            </button>
            {isAdmin && (
              <button
                type="button"
                onClick={() => {
                  if (stadium) {
                    setAdminBoundaryForm({
                      straight: stadium.boundary_straight_m
                        ? String(stadium.boundary_straight_m)
                        : "",
                      squareOff: stadium.boundary_square_off_m
                        ? String(stadium.boundary_square_off_m)
                        : "",
                      squareLeg: stadium.boundary_square_leg_m
                        ? String(stadium.boundary_square_leg_m)
                        : "",
                      verified: stadium.dimensions_verified,
                    });
                  }
                  setShowAdminDrawer(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-cyan-300 hover:bg-slate-800"
              >
                <Settings className="h-3.5 w-3.5" /> Admin
              </button>
            )}
          </div>
        </div>

        {/* Match Situation Inputs & Manual Live Adaptation */}
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2 text-xs">
          <div>
            <label className="text-[10px] text-slate-400 block mb-0.5">Format</label>
            <select
              value={format}
              onChange={(e) => onChangeFormat(e.target.value)}
              className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white"
            >
              <option value="T20">T20</option>
              <option value="ODI">ODI</option>
              <option value="Test">Test</option>
              <option value="Domestic">Domestic</option>
            </select>
          </div>
          <div>
            <label className="text-[10px] text-slate-400 block mb-0.5">Innings</label>
            <select
              value={inningsNumber}
              onChange={(e) => onChangeInningsNumber(Number(e.target.value))}
              className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white"
            >
              <option value={1}>1st Innings</option>
              <option value={2}>2nd Innings</option>
            </select>
          </div>
          <div>
            <label className="text-[10px] text-slate-400 block mb-0.5">Over</label>
            <input
              type="number"
              min={1}
              max={90}
              value={overNumber}
              onChange={(e) => onChangeOverNumber(Math.max(1, Number(e.target.value) || 1))}
              className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white"
            />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 block mb-0.5">Score</label>
            <input
              type="number"
              min={0}
              value={currentScore}
              onChange={(e) => onChangeCurrentScore(Math.max(0, Number(e.target.value) || 0))}
              className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white"
            />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 block mb-0.5">Wickets</label>
            <input
              type="number"
              min={0}
              max={10}
              value={wicketsLost}
              onChange={(e) =>
                onChangeWicketsLost(Math.min(10, Math.max(0, Number(e.target.value) || 0)))
              }
              className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white"
            />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 block mb-0.5">Target (opt)</label>
            <input
              type="number"
              min={1}
              placeholder="—"
              value={targetScore ?? ""}
              onChange={(e) =>
                onChangeTargetScore(e.target.value ? Number(e.target.value) : null)
              }
              className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs text-white"
            />
          </div>

          {/* Manual Ball Adaptation Controls */}
          <div className="col-span-2 flex flex-col justify-end">
            <span className="text-[10px] text-slate-400 mb-1 flex justify-between">
              <span>Live Ball Adapter ({recentBalls.length}b)</span>
              {recentBalls.length > 0 && (
                <button
                  type="button"
                  onClick={onClearBalls}
                  className="text-cyan-400 hover:underline"
                >
                  Clear
                </button>
              )}
            </span>
            <div className="flex items-center gap-1">
              {[0, 1, 2, 4, 6].map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => onLogBall(r, false)}
                  className="flex-1 rounded border border-slate-700 bg-slate-900 py-1 text-[11px] font-mono text-slate-200 hover:border-cyan-500"
                >
                  {r}
                </button>
              ))}
              <button
                type="button"
                onClick={() => onLogBall(0, true)}
                className="flex-1 rounded border border-rose-500/50 bg-rose-950/60 py-1 text-[11px] font-mono font-bold text-rose-200 hover:bg-rose-900/70"
              >
                W
              </button>
            </div>
          </div>
        </div>

        {/* Rule Validation Banner + Save Custom Setup */}
        <div className="mt-3 pt-3 border-t border-slate-800/80 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          {validation && (
            <div className="flex-1 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                {validation.is_legal ? (
                  <span className="inline-flex items-center gap-1.5 font-semibold text-emerald-300">
                    <CheckCircle2 className="h-4 w-4" />
                    Legal under {validation.rule_applied.name}
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 font-semibold text-rose-300">
                    <AlertOctagon className="h-4 w-4" />
                    Illegal Placement ({validation.violations.length} rule violation)
                  </span>
                )}
                <span className="text-[11px] text-slate-400 font-mono">
                  In Circle: {validation.inside_circle_count} • Outside:{" "}
                  {validation.outside_circle_count} • Behind Sq Leg:{" "}
                  {validation.behind_square_leg_count}
                </span>
                {!validation.is_legal && validation.corrected_fielders && (
                  <button
                    type="button"
                    onClick={onFixIllegal}
                    className="inline-flex items-center gap-1 rounded-md bg-rose-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-rose-500"
                  >
                    <Wrench className="h-3 w-3" /> Auto-Correct Field
                  </button>
                )}
              </div>
              {!validation.is_legal &&
                validation.violations.map((v) => (
                  <p
                    key={v.code}
                    className="text-[11px] text-rose-200/90 bg-rose-950/30 border border-rose-500/30 rounded px-2 py-1"
                  >
                    <strong>[{v.scope}]</strong> {v.message} — <em>{v.suggested_fix}</em>
                  </p>
                ))}
            </div>
          )}

          {canWriteScouting && (
            <form onSubmit={handleSave} className="flex items-center gap-2 shrink-0">
              <input
                type="text"
                value={saveName}
                onChange={(e) => setSaveName(e.target.value)}
                placeholder="Save tactical setup name..."
                className="w-44 sm:w-52 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
              />
              <button
                type="submit"
                disabled={saving || !validation?.is_legal || !saveName.trim()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-45"
              >
                <BookmarkPlus className="h-3.5 w-3.5" />
                {saving ? "Saving..." : "Save Field"}
              </button>
            </form>
          )}
        </div>
      </div>

      {/* Saved Configurations & Comparison Drawer */}
      {showSavedDrawer && (
        <div className="rounded-xl border border-purple-500/35 bg-[#0e152b] p-4 shadow-xl">
          <div className="flex items-center justify-between mb-3">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-purple-200">
              Saved Tactical Configurations ({fielders.length} fielders active)
            </h4>
            <button
              type="button"
              onClick={() => setShowSavedDrawer(false)}
              className="text-slate-400 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          {savedConfigs.length === 0 ? (
            <p className="text-xs text-slate-400">
              No saved custom field setups yet. Save a legal placement above to revisit or compare later.
            </p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
              {savedConfigs.map((cfg) => (
                <div
                  key={cfg.id}
                  className="rounded-lg border border-slate-800 bg-slate-900/80 p-2.5 text-xs space-y-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold text-white">{cfg.name}</p>
                      <p className="text-[10px] text-slate-400">
                        {cfg.format} Over {cfg.over_number} • {cfg.strategy_mode}
                      </p>
                    </div>
                    <span className="text-[10px] text-emerald-300 flex items-center gap-1">
                      <ShieldCheck className="h-3 w-3" /> Legal
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => onLoadConfig(cfg)}
                      className="flex-1 rounded bg-cyan-600/80 px-2 py-1 text-[11px] font-medium text-white hover:bg-cyan-500"
                    >
                      Load
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        onToggleCompare(compareConfigId === cfg.id ? null : cfg)
                      }
                      className={`inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium border ${
                        compareConfigId === cfg.id
                          ? "border-purple-400 bg-purple-600 text-white"
                          : "border-slate-700 bg-slate-800 text-slate-300"
                      }`}
                    >
                      <GitCompare className="h-3 w-3" />
                      {compareConfigId === cfg.id ? "Comparing" : "Compare"}
                    </button>
                    <button
                      type="button"
                      onClick={() => onDeleteConfig(cfg.id)}
                      className="rounded border border-rose-500/40 bg-rose-950/60 p-1 text-rose-300 hover:bg-rose-900/70"
                      title="Delete configuration"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Admin Controls Modal */}
      {isAdmin && showAdminDrawer && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-2xl max-h-[88vh] overflow-y-auto rounded-2xl border border-cyan-500/40 bg-[#0b1326] p-5 shadow-2xl space-y-5">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Settings className="h-4 w-4 text-cyan-400" />
                Administrator — Stadium, Boundaries & Providers ({stadiums.length} venues)
              </h3>
              <button
                type="button"
                onClick={() => setShowAdminDrawer(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Platform Provider Settings */}
            {platformConfig && (
              <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 text-xs">
                <p className="font-semibold text-cyan-300">Data & Weather Providers</p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="text-[10px] text-slate-400 block mb-1">
                      Weather Provider
                    </label>
                    <select
                      value={platformConfig.weather_provider}
                      onChange={(e) =>
                        onUpdatePlatformConfig({ weather_provider: e.target.value })
                      }
                      className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white"
                    >
                      <option value="open_meteo">Open-Meteo (Live Zero-Key)</option>
                      <option value="openweathermap">
                        OpenWeatherMap (
                        {platformConfig.weather_api_key_configured
                          ? "API Key Configured"
                          : "Key Missing"}
                        )
                      </option>
                    </select>
                  </div>
                  <div>
                    <label className="text-[10px] text-slate-400 block mb-1">
                      Live Match Adaptation Source
                    </label>
                    <select
                      value={platformConfig.live_match_provider}
                      onChange={(e) =>
                        onUpdatePlatformConfig({ live_match_provider: e.target.value })
                      }
                      className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white"
                    >
                      <option value="manual">Manual Ball-by-Ball Adapter</option>
                      <option value="cricapi">
                        CricAPI Feed (
                        {platformConfig.cricket_api_key_configured
                          ? "API Key Configured"
                          : "Key Missing"}
                        )
                      </option>
                    </select>
                  </div>
                </div>
              </div>
            )}

            {/* Update Selected Stadium Boundaries */}
            {stadium && (
              <div className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 text-xs">
                <p className="font-semibold text-white">
                  Edit Verified Dimensions — {stadium.name}
                </p>
                <div className="grid grid-cols-3 gap-2">
                  <div>
                    <label className="text-[10px] text-slate-400 block mb-1">
                      Straight (m)
                    </label>
                    <input
                      type="number"
                      step="0.5"
                      value={adminBoundaryForm.straight}
                      onChange={(e) =>
                        setAdminBoundaryForm((f) => ({ ...f, straight: e.target.value }))
                      }
                      className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
                    />
                  </div>
                  <div>
                    <label className="text-[10px] text-slate-400 block mb-1">
                      Square Off (m)
                    </label>
                    <input
                      type="number"
                      step="0.5"
                      value={adminBoundaryForm.squareOff}
                      onChange={(e) =>
                        setAdminBoundaryForm((f) => ({ ...f, squareOff: e.target.value }))
                      }
                      className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
                    />
                  </div>
                  <div>
                    <label className="text-[10px] text-slate-400 block mb-1">
                      Square Leg (m)
                    </label>
                    <input
                      type="number"
                      step="0.5"
                      value={adminBoundaryForm.squareLeg}
                      onChange={(e) =>
                        setAdminBoundaryForm((f) => ({ ...f, squareLeg: e.target.value }))
                      }
                      className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
                    />
                  </div>
                </div>
                <label className="inline-flex items-center gap-2 text-slate-300">
                  <input
                    type="checkbox"
                    checked={adminBoundaryForm.verified}
                    onChange={(e) =>
                      setAdminBoundaryForm((f) => ({ ...f, verified: e.target.checked }))
                    }
                  />
                  Mark ground dimensions as surveyed/verified
                </label>
                <div>
                  <button
                    type="button"
                    onClick={() =>
                      onUpdateStadium(stadium.id, {
                        boundary_straight_m: adminBoundaryForm.straight
                          ? Number(adminBoundaryForm.straight)
                          : null,
                        boundary_square_off_m: adminBoundaryForm.squareOff
                          ? Number(adminBoundaryForm.squareOff)
                          : null,
                        boundary_square_leg_m: adminBoundaryForm.squareLeg
                          ? Number(adminBoundaryForm.squareLeg)
                          : null,
                        dimensions_verified: adminBoundaryForm.verified,
                      })
                    }
                    className="rounded-lg bg-cyan-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-cyan-400"
                  >
                    Save Stadium Dimensions
                  </button>
                </div>
              </div>
            )}

            {/* Add New Stadium */}
            <div className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 text-xs">
              <p className="font-semibold text-purple-200 flex items-center gap-1.5">
                <Plus className="h-3.5 w-3.5" /> Register Additional Stadium
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                <input
                  placeholder="Code (e.g. brabourne)"
                  value={newStadium.code}
                  onChange={(e) => setNewStadium((s) => ({ ...s, code: e.target.value }))}
                  className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
                />
                <input
                  placeholder="Full Stadium Name"
                  value={newStadium.name}
                  onChange={(e) => setNewStadium((s) => ({ ...s, name: e.target.value }))}
                  className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
                />
                <input
                  placeholder="Short Name"
                  value={newStadium.short_name}
                  onChange={(e) =>
                    setNewStadium((s) => ({ ...s, short_name: e.target.value }))
                  }
                  className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
                />
                <input
                  placeholder="City"
                  value={newStadium.city}
                  onChange={(e) => setNewStadium((s) => ({ ...s, city: e.target.value }))}
                  className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
                />
                <input
                  placeholder="Country"
                  value={newStadium.country}
                  onChange={(e) =>
                    setNewStadium((s) => ({ ...s, country: e.target.value }))
                  }
                  className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
                />
                <input
                  placeholder="Timezone (e.g. Asia/Kolkata)"
                  value={newStadium.timezone}
                  onChange={(e) =>
                    setNewStadium((s) => ({ ...s, timezone: e.target.value }))
                  }
                  className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
                />
              </div>
              <button
                type="button"
                disabled={!newStadium.code || !newStadium.name}
                onClick={async () => {
                  await onCreateStadium({
                    code: newStadium.code,
                    name: newStadium.name,
                    short_name: newStadium.short_name || newStadium.name.slice(0, 12),
                    city: newStadium.city || "Unknown",
                    country: newStadium.country || "Unknown",
                    latitude: Number(newStadium.latitude) || 0,
                    longitude: Number(newStadium.longitude) || 0,
                    timezone: newStadium.timezone || "UTC",
                  });
                  setNewStadium({
                    code: "",
                    name: "",
                    short_name: "",
                    city: "",
                    country: "",
                    latitude: "19.0",
                    longitude: "72.8",
                    timezone: "UTC",
                  });
                }}
                className="rounded-lg border border-purple-500/50 bg-purple-600/80 px-3 py-1.5 font-semibold text-white hover:bg-purple-500 disabled:opacity-40"
              >
                Add Stadium
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

