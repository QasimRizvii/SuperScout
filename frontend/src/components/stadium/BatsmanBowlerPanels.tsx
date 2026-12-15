"use client";

import React, { useState } from "react";
import {
  Activity,
  Crosshair,
  Search,
  ShieldAlert,
  Sparkles,
  Target,
  UserCheck,
} from "lucide-react";
import type {
  BatsmanIntelResponse,
  BowlerIntelResponse,
  BowlingStrategyResponse,
  FielderMarker,
  OpponentWeaknessResponse,
  PlayerOptionItem,
  WindAnalysisResponse,
} from "@/types/stadium";

const BOWLER_STYLE_OPTIONS = [
  { value: "right_arm_fast", label: "Right-arm Fast" },
  { value: "left_arm_fast", label: "Left-arm Fast" },
  { value: "right_arm_medium", label: "Right-arm Medium" },
  { value: "left_arm_medium", label: "Left-arm Medium" },
  { value: "right_arm_off_spin", label: "Right-arm Off-spin" },
  { value: "right_arm_leg_spin", label: "Right-arm Leg-spin" },
  { value: "left_arm_orthodox", label: "Left-arm Orthodox" },
  { value: "left_arm_wrist_spin", label: "Left-arm Wrist-spin" },
];

export function BatsmanLeftPanel({
  players,
  strikerId,
  nonStrikerId,
  onSelectStriker,
  onSelectNonStriker,
  onSearchPlayers,
  batterHand,
  onChangeBatterHand,
  batsmanIntel,
  loading,
}: {
  players: PlayerOptionItem[];
  strikerId: number | null;
  nonStrikerId: number | null;
  onSelectStriker: (id: number | null) => void;
  onSelectNonStriker: (id: number | null) => void;
  onSearchPlayers: (q: string) => void;
  batterHand: "RHB" | "LHB";
  onChangeBatterHand: (hand: "RHB" | "LHB") => void;
  batsmanIntel: BatsmanIntelResponse | null;
  loading: boolean;
}) {
  const [searchTerm, setSearchTerm] = useState("");

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-slate-800/90 bg-[#0b1326]/95 p-3.5 shadow-lg">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <UserCheck className="h-4 w-4 text-cyan-400" />
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
            Batsman Analysis
          </h3>
        </div>
        <div className="inline-flex rounded-md border border-slate-700 bg-slate-900 p-0.5">
          {(["RHB", "LHB"] as const).map((h) => (
            <button
              key={h}
              type="button"
              onClick={() => onChangeBatterHand(h)}
              className={`px-2 py-0.5 text-[10px] font-semibold rounded ${
                batterHand === h ? "bg-cyan-500 text-slate-950" : "text-slate-400"
              }`}
            >
              {h}
            </button>
          ))}
        </div>
      </div>

      {/* Player Search Input */}
      <div className="relative">
        <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
        <input
          type="text"
          value={searchTerm}
          onChange={(e) => {
            setSearchTerm(e.target.value);
            onSearchPlayers(e.target.value);
          }}
          placeholder="Search database players..."
          className="w-full rounded-lg border border-slate-700/80 bg-slate-950/90 pl-8 pr-2.5 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
        />
      </div>

      <div className="grid grid-cols-1 gap-2">
        <div>
          <label className="text-[10px] font-medium text-slate-400 block mb-1">
            Striker
          </label>
          <select
            aria-label="Select Striker"
            value={strikerId ?? ""}
            onChange={(e) =>
              onSelectStriker(e.target.value ? Number(e.target.value) : null)
            }
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="">Default Profile ({batterHand})</option>
            {players.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.role})
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="text-[10px] font-medium text-slate-400 block mb-1">
            Non-Striker
          </label>
          <select
            aria-label="Select Non-Striker"
            value={nonStrikerId ?? ""}
            onChange={(e) =>
              onSelectNonStriker(e.target.value ? Number(e.target.value) : null)
            }
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="">None Selected</option>
            {players.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.role})
              </option>
            ))}
          </select>
        </div>
      </div>

      {loading ? (
        <div className="space-y-2 py-4">
          <div className="h-12 rounded-lg bg-slate-800/60 animate-pulse" />
          <div className="h-24 rounded-lg bg-slate-800/60 animate-pulse" />
        </div>
      ) : batsmanIntel ? (
        <>
          <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5">
            <div className="flex items-center justify-between gap-2">
              <div>
                <p className="text-sm font-semibold text-white">
                  {batsmanIntel.player_name}
                </p>
                <p className="text-[10px] text-slate-400">
                  {batsmanIntel.batting_style || batsmanIntel.role} •{" "}
                  {batsmanIntel.sample_matches} matches ({batsmanIntel.sample_balls} balls)
                </p>
              </div>
              {batsmanIntel.inferred_batting_position && (
                <span className="rounded bg-blue-950/70 border border-blue-500/30 px-1.5 py-0.5 text-[10px] text-blue-200">
                  Pos #{batsmanIntel.inferred_batting_position}
                </span>
              )}
            </div>

            <div className="mt-2.5 grid grid-cols-3 gap-1.5 text-center text-[11px]">
              <div className="rounded bg-slate-950/80 py-1.5 px-1">
                <span className="text-[9px] text-slate-400 block">Runs / Avg</span>
                <strong className="text-white">
                  {batsmanIntel.runs} / {batsmanIntel.average ?? "—"}
                </strong>
              </div>
              <div className="rounded bg-slate-950/80 py-1.5 px-1">
                <span className="text-[9px] text-slate-400 block">Strike Rate</span>
                <strong className="text-cyan-300">{batsmanIntel.strike_rate}</strong>
              </div>
              <div className="rounded bg-slate-950/80 py-1.5 px-1">
                <span className="text-[9px] text-slate-400 block">Dot / Bnd%</span>
                <strong className="text-purple-300">
                  {batsmanIntel.dot_ball_pct}% / {batsmanIntel.boundary_pct}%
                </strong>
              </div>
            </div>
          </div>

          {/* Pace vs Spin Split */}
          {(batsmanIntel.vs_pace || batsmanIntel.vs_spin) && (
            <div className="space-y-1.5">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Bowling Style Splits
              </p>
              {[
                { label: "vs Pace", sp: batsmanIntel.vs_pace },
                { label: "vs Spin", sp: batsmanIntel.vs_spin },
              ].map(({ label, sp }) =>
                sp ? (
                  <div
                    key={label}
                    className="flex items-center justify-between rounded-md border border-slate-800 bg-slate-900/60 px-2.5 py-1.5 text-[11px]"
                  >
                    <span className="text-slate-300 font-medium">{label}</span>
                    <span className="font-mono text-slate-200">
                      SR <strong className="text-cyan-300">{sp.strike_rate}</strong> •{" "}
                      Dot {sp.dot_pct}% ({sp.balls}b)
                    </span>
                  </div>
                ) : null
              )}
            </div>
          )}

          {/* Estimated Scoring Zone Heat Weights */}
          {batsmanIntel.estimated_zones.length > 0 && (
            <div className="space-y-1.5">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Estimated Field Zones (Inferred)
              </p>
              <div className="space-y-1.5">
                {batsmanIntel.estimated_zones.slice(0, 5).map((z) => (
                  <div key={z.zone} className="text-[11px]">
                    <div className="flex justify-between text-slate-300">
                      <span>{z.zone}</span>
                      <span className="font-mono text-cyan-300">
                        {z.tendency_score.toFixed(0)}
                      </span>
                    </div>
                    <div className="mt-0.5 h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${
                          z.is_boundary_zone ? "bg-purple-500" : "bg-cyan-500"
                        }`}
                        style={{ width: `${Math.min(100, Math.max(8, z.tendency_score))}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <p className="text-[10px] text-slate-500 leading-snug">
            {batsmanIntel.data_availability_note}
          </p>
        </>
      ) : (
        <div className="rounded-lg border border-slate-800/80 bg-slate-900/50 p-3 text-xs text-slate-400">
          Select any batsman above to load ball-by-ball statistics, pace/spin splits, and estimated scoring zones.
        </div>
      )}
    </div>
  );
}

export function RecommendationsRightPanel({
  players,
  bowlerId,
  onSelectBowler,
  bowlerStyle,
  onChangeBowlerStyle,
  bowlerIntel,
  weakness,
  bowlingStrategy,
  windSummary,
  tacticalSummary,
  confidenceScore,
  selectedFielder,
  loading,
}: {
  players: PlayerOptionItem[];
  bowlerId: number | null;
  onSelectBowler: (id: number | null) => void;
  bowlerStyle: string;
  onChangeBowlerStyle: (style: string) => void;
  bowlerIntel: BowlerIntelResponse | null;
  weakness: OpponentWeaknessResponse | null;
  bowlingStrategy: BowlingStrategyResponse | null;
  windSummary: WindAnalysisResponse | null;
  tacticalSummary: string;
  confidenceScore: number | null;
  selectedFielder: FielderMarker | null;
  loading: boolean;
}) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-slate-800/90 bg-[#0b1326]/95 p-3.5 shadow-lg">
      {/* Selected Bowler & Style */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Target className="h-4 w-4 text-purple-400" />
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
            Bowler & AI Tactics
          </h3>
        </div>
        {confidenceScore !== null && (
          <span className="rounded-full border border-cyan-500/40 bg-cyan-950/60 px-2 py-0.5 text-[10px] font-semibold text-cyan-200">
            Conf: {confidenceScore.toFixed(0)}%
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 gap-2">
        <select
          aria-label="Select Bowler"
          value={bowlerId ?? ""}
          onChange={(e) =>
            onSelectBowler(e.target.value ? Number(e.target.value) : null)
          }
          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100"
        >
          <option value="">Generic Bowler Profile</option>
          {players.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} ({p.bowling_style || p.role})
            </option>
          ))}
        </select>

        <select
          aria-label="Bowler Style"
          value={bowlerStyle}
          onChange={(e) => onChangeBowlerStyle(e.target.value)}
          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100"
        >
          {BOWLER_STYLE_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      {bowlerIntel && (
        <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5 text-[11px]">
          <div className="flex justify-between items-center">
            <span className="font-semibold text-white">{bowlerIntel.player_name}</span>
            <span className="text-cyan-300 font-mono">
              Econ {bowlerIntel.economy} • {bowlerIntel.wickets}w
            </span>
          </div>
          <p className="text-[10px] text-slate-400 mt-0.5">
            {bowlerIntel.balls_bowled} balls • Dot {bowlerIntel.dot_ball_pct}% • Bnd{" "}
            {bowlerIntel.boundary_conceded_pct}%
          </p>
        </div>
      )}

      {/* Selected Fielder Deep Inspection */}
      {selectedFielder && (
        <div className="rounded-lg border border-purple-500/40 bg-purple-950/25 p-2.5 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-purple-200 flex items-center gap-1.5">
              <Crosshair className="h-3.5 w-3.5" /> {selectedFielder.position}
            </span>
            <span className="font-mono text-[10px] text-slate-300">
              {selectedFielder.distance_m}m • {selectedFielder.zone}
            </span>
          </div>
          <p className="mt-1 text-[11px] text-slate-200">{selectedFielder.purpose}</p>
          {selectedFielder.shot_restricted && (
            <p className="mt-1 text-[10px] text-cyan-300">
              Restricts: {selectedFielder.shot_restricted}
            </p>
          )}
          {selectedFielder.risk_introduced && (
            <p className="mt-0.5 text-[10px] text-amber-300">
              Risk: {selectedFielder.risk_introduced}
            </p>
          )}
          {!selectedFielder.is_valid && selectedFielder.violation_reason && (
            <p className="mt-1 text-[10px] font-semibold text-rose-300">
              Rule Alert: {selectedFielder.violation_reason}
            </p>
          )}
        </div>
      )}

      {/* Opponent Weakness Predictions */}
      <div className="space-y-1.5">
        <div className="flex items-center gap-1.5">
          <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
          <h4 className="text-[10px] font-semibold uppercase tracking-wider text-slate-300">
            Opponent Weakness Evidence
          </h4>
        </div>
        {weakness && weakness.vulnerabilities.length > 0 ? (
          <div className="space-y-1.5 max-h-44 overflow-y-auto pr-1">
            {weakness.vulnerabilities.slice(0, 3).map((v) => (
              <div
                key={`${v.category}-${v.title}`}
                className="rounded-lg border border-slate-800 bg-slate-900/75 p-2 text-[11px]"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-100">{v.title}</span>
                  <span className="rounded bg-amber-950/80 border border-amber-500/30 px-1.5 py-0.5 text-[9px] text-amber-200">
                    {v.confidence}
                  </span>
                </div>
                <p className="mt-1 text-[10px] text-slate-300 leading-snug">
                  {v.recommendation}
                </p>
                <p className="mt-0.5 text-[9px] text-slate-500">
                  Sample: {v.sample_balls}b • SR {v.strike_rate} • Dots {v.dot_pct}%
                </p>
              </div>
            ))}
          </div>
        ) : (
          <p className="rounded-lg border border-slate-800 bg-slate-900/50 p-2 text-[11px] text-slate-400">
            {weakness?.evidence_summary ||
              "Select a batsman with >= 24 historical balls to uncover verified vulnerabilities."}
          </p>
        )}
      </div>

      {/* Over-by-Over Bowling Strategy */}
      {loading ? (
        <div className="h-28 rounded-lg bg-slate-800/60 animate-pulse" />
      ) : bowlingStrategy ? (
        <div className="space-y-2 border-t border-slate-800 pt-2.5">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-cyan-300">
              <Sparkles className="h-3.5 w-3.5" /> Over-by-Over Bowling Plan
            </span>
            <span className="text-[10px] text-slate-400">
              End: {bowlingStrategy.recommended_end.toUpperCase()}
            </span>
          </div>
          <p className="text-[11px] text-slate-300 leading-snug">{tacticalSummary}</p>
          <div className="space-y-1 max-h-48 overflow-y-auto pr-1">
            {bowlingStrategy.over_plan.map((b) => (
              <div
                key={b.ball_number}
                className="flex items-start gap-2 rounded border border-slate-800/80 bg-slate-950/70 px-2 py-1.5 text-[10px]"
              >
                <span className="font-mono font-bold text-cyan-400 shrink-0">
                  B{b.ball_number}
                </span>
                <div>
                  <span className="font-semibold text-white">
                    {b.delivery_type} ({b.length}, {b.line})
                  </span>
                  <p className="text-slate-400 mt-0.5">{b.reasoning}</p>
                </div>
              </div>
            ))}
          </div>
          {windSummary && (
            <p className="text-[9px] text-slate-500 flex items-center gap-1">
              <Activity className="h-3 w-3 shrink-0" />
              {windSummary.contextual_disclaimer}
            </p>
          )}
        </div>
      ) : null}
    </div>
  );
}

