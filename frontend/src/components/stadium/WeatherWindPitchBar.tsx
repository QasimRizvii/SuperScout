"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  CloudRain,
  Compass,
  Droplets,
  Gauge,
  RefreshCw,
  Thermometer,
  Wind,
} from "lucide-react";
import type {
  PitchConditionResponse,
  StadiumProfile,
  WeatherIntelligence,
  WindAnalysisResponse,
} from "@/types/stadium";

interface WeatherWindPitchBarProps {
  stadium: StadiumProfile | null;
  weather: WeatherIntelligence | null;
  weatherLoading: boolean;
  onRefreshWeather: () => void;
  windAnalysis: WindAnalysisResponse | null;
  bowlingEnd: "north" | "south";
  onChangeBowlingEnd: (end: "north" | "south") => void;
  deliveryType: string;
  onChangeDeliveryType: (dt: string) => void;
  pitchAnalysis: PitchConditionResponse | null;
}

const DELIVERY_OPTIONS = [
  { value: "outswinger", label: "Outswinger" },
  { value: "inswinger", label: "Inswinger" },
  { value: "good_length", label: "Hard / Good Length" },
  { value: "yorker", label: "Yorker" },
  { value: "bouncer", label: "Bouncer / Short" },
  { value: "off_cutter", label: "Off Cutter / Slower" },
  { value: "stock_spin", label: "Stock Spin" },
  { value: "googly", label: "Googly / Wrong'un" },
];

function formatVal(val: number | null | undefined, suffix = ""): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "Unavailable";
  return `${val}${suffix}`;
}

export default function WeatherWindPitchBar({
  stadium,
  weather,
  weatherLoading,
  onRefreshWeather,
  windAnalysis,
  bowlingEnd,
  onChangeBowlingEnd,
  deliveryType,
  onChangeDeliveryType,
  pitchAnalysis,
}: WeatherWindPitchBarProps) {
  const [showHourly, setShowHourly] = useState(false);

  const weatherUnavailable = !weather || weather.status === "unavailable";

  return (
    <div className="grid grid-cols-1 xl:grid-cols-3 gap-3">
      {/* 1. Live Weather Intelligence Card */}
      <div className="rounded-xl border border-slate-800/90 bg-[#0b1326]/95 p-3.5 shadow-lg">
        <div className="flex items-center justify-between gap-2 mb-2.5">
          <div className="flex items-center gap-2">
            <CloudRain className="h-4 w-4 text-cyan-400" />
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
              Weather Intelligence
            </h3>
            {weather && (
              <span
                className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                  weather.status === "live"
                    ? "bg-emerald-950/80 text-emerald-300 border border-emerald-500/40"
                    : "bg-amber-950/80 text-amber-300 border border-amber-500/40"
                }`}
              >
                {weather.status === "live" ? `${weather.provider_name} live` : "Unavailable"}
              </span>
            )}
          </div>
          <div className="flex items-center gap-1.5">
            {weather?.hourly_forecast && weather.hourly_forecast.length > 0 && (
              <button
                type="button"
                onClick={() => setShowHourly((v) => !v)}
                className="text-[11px] font-medium text-cyan-300 hover:text-cyan-200 underline-offset-2 hover:underline"
              >
                {showHourly ? "Hide Forecast" : "Hourly Match Window"}
              </button>
            )}
            <button
              type="button"
              onClick={onRefreshWeather}
              disabled={weatherLoading}
              title="Refresh live forecast"
              className="rounded-md border border-slate-700 bg-slate-900 p-1 text-slate-300 hover:text-cyan-300 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${weatherLoading ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>

        {weatherUnavailable ? (
          <div className="rounded-lg border border-amber-500/30 bg-amber-950/30 p-2.5 text-xs text-amber-200 flex items-start gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
            <div>
              <p className="font-medium">Live telemetry unavailable</p>
              <p className="text-[11px] text-amber-200/80 mt-0.5">
                {weather?.error_message || "Select a stadium or retry weather fetch."}
              </p>
            </div>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-3 sm:grid-cols-6 xl:grid-cols-3 gap-2 text-xs">
              <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-2.5 py-1.5">
                <span className="text-[10px] text-slate-400 flex items-center gap-1">
                  <Thermometer className="h-3 w-3 text-cyan-400" /> Temp
                </span>
                <p className="font-semibold text-white mt-0.5">
                  {formatVal(weather.temperature_c, "°C")}
                </p>
                <p className="text-[10px] text-slate-400">
                  Feels {formatVal(weather.feels_like_c, "°C")}
                </p>
              </div>
              <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-2.5 py-1.5">
                <span className="text-[10px] text-slate-400 flex items-center gap-1">
                  <Droplets className="h-3 w-3 text-sky-400" /> Humidity
                </span>
                <p className="font-semibold text-white mt-0.5">
                  {formatVal(weather.humidity_pct, "%")}
                </p>
                <p className="text-[10px] text-slate-400">
                  Cloud {formatVal(weather.cloud_cover_pct, "%")}
                </p>
              </div>
              <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-2.5 py-1.5">
                <span className="text-[10px] text-slate-400 flex items-center gap-1">
                  <Gauge className="h-3 w-3 text-purple-400" /> Pressure
                </span>
                <p className="font-semibold text-white mt-0.5">
                  {formatVal(weather.pressure_hpa, " hPa")}
                </p>
                <p className="text-[10px] text-slate-400">
                  Vis {formatVal(weather.visibility_km, " km")}
                </p>
              </div>
            </div>
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-300">
              <span>
                Rain prob: <strong className="text-cyan-300">{formatVal(weather.rain_probability_pct, "%")}</strong> •{" "}
                Rainfall: <strong>{formatVal(weather.rainfall_mm, " mm")}</strong>
              </span>
              <span className="text-[10px] text-slate-400">
                {weather.condition} • Updated {new Date(weather.fetched_at).toLocaleTimeString()}
              </span>
            </div>
            {weather.match_window_summary && (
              <p className="mt-1.5 text-[11px] text-slate-400 leading-relaxed">
                {weather.match_window_summary}
              </p>
            )}
          </>
        )}

        {showHourly && weather && weather.hourly_forecast.length > 0 && (
          <div className="mt-2.5 pt-2 border-t border-slate-800 grid grid-cols-4 sm:grid-cols-6 gap-1.5 max-h-28 overflow-y-auto">
            {weather.hourly_forecast.slice(0, 12).map((pt) => (
              <div
                key={pt.time_iso}
                className="rounded border border-slate-800 bg-slate-950/70 p-1.5 text-center text-[10px]"
              >
                <div className="text-slate-400 font-mono">
                  {pt.time_iso.slice(11, 16) || pt.time_iso}
                </div>
                <div className="text-white font-semibold mt-0.5">
                  {formatVal(pt.temperature_c, "°")}
                </div>
                <div className="text-cyan-300">
                  {formatVal(pt.rain_probability_pct, "% rain")}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 2. Wind Direction & Bowling Intelligence */}
      <div className="rounded-xl border border-slate-800/90 bg-[#0b1326]/95 p-3.5 shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
          <div className="flex items-center gap-2">
            <Wind className="h-4 w-4 text-cyan-400" />
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
              Wind & Bowling Vector
            </h3>
          </div>
          <div className="flex items-center gap-1.5">
            <select
              aria-label="Bowling end"
              value={bowlingEnd}
              onChange={(e) => onChangeBowlingEnd(e.target.value as "north" | "south")}
              className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-100"
            >
              <option value="north">From {stadium?.north_end_name || "North End"}</option>
              <option value="south">From {stadium?.south_end_name || "South End"}</option>
            </select>
            <select
              aria-label="Delivery type"
              value={deliveryType}
              onChange={(e) => onChangeDeliveryType(e.target.value)}
              className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-100"
            >
              {DELIVERY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {/* Interactive Compass Rose */}
          <div className="relative flex h-16 w-16 shrink-0 items-center justify-center rounded-full border border-cyan-500/40 bg-slate-950">
            <Compass className="h-12 w-12 text-slate-700" />
            {windAnalysis?.wind_direction_deg !== null &&
              windAnalysis?.wind_direction_deg !== undefined && (
                <div
                  className="absolute inset-0 flex items-center justify-center transition-transform duration-300"
                  style={{ transform: `rotate(${windAnalysis.wind_direction_deg}deg)` }}
                >
                  <div className="h-11 w-0.5 bg-gradient-to-b from-cyan-400 to-transparent rounded-full" />
                </div>
              )}
            <span className="absolute bottom-1 text-[9px] font-mono text-cyan-300">
              {windAnalysis?.compass_cardinal || "--"}
            </span>
          </div>

          <div className="grid grid-cols-3 gap-1.5 flex-1 text-[11px]">
            <div className="rounded bg-slate-900/90 border border-slate-800 px-2 py-1">
              <span className="text-[10px] text-slate-400">Speed</span>
              <p className="font-semibold text-white">
                {formatVal(windAnalysis?.wind_speed_kmh, " km/h")}
              </p>
            </div>
            <div className="rounded bg-slate-900/90 border border-slate-800 px-2 py-1">
              <span className="text-[10px] text-slate-400">Head / Tail</span>
              <p className="font-semibold text-cyan-300">
                {windAnalysis?.headwind_kmh && windAnalysis.headwind_kmh > 0.5
                  ? `${windAnalysis.headwind_kmh} Head`
                  : windAnalysis?.tailwind_kmh && windAnalysis.tailwind_kmh > 0.5
                  ? `${windAnalysis.tailwind_kmh} Tail`
                  : "Neutral"}
              </p>
            </div>
            <div className="rounded bg-slate-900/90 border border-slate-800 px-2 py-1">
              <span className="text-[10px] text-slate-400">Crosswind</span>
              <p className="font-semibold text-purple-300">
                {formatVal(windAnalysis?.crosswind_kmh, " km/h")}
              </p>
            </div>
          </div>
        </div>

        {windAnalysis && (
          <div className="mt-2 space-y-1 text-[11px]">
            <p className="text-cyan-200/90 font-medium">{windAnalysis.preferred_end_hint}</p>
            {windAnalysis.effects.slice(0, 2).map((eff) => (
              <p key={eff.factor} className="text-slate-400 leading-snug">
                <strong className="text-slate-200">{eff.factor}:</strong> {eff.assessment}
              </p>
            ))}
          </div>
        )}
      </div>

      {/* 3. Pitch Condition Analysis Card */}
      <div className="rounded-xl border border-slate-800/90 bg-[#0b1326]/95 p-3.5 shadow-lg">
        <div className="flex items-center justify-between gap-2 mb-2.5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
            Pitch & Historical Venue Profile
          </h3>
          {pitchAnalysis && (
            <span className="rounded-full border border-purple-500/40 bg-purple-950/60 px-2 py-0.5 text-[10px] font-semibold text-purple-200">
              {pitchAnalysis.primary_label}
            </span>
          )}
        </div>

        {pitchAnalysis ? (
          <>
            <div className="grid grid-cols-4 gap-1.5 text-center text-[11px]">
              {[
                ["Pace", pitchAnalysis.assessed_characteristics?.pace_rating],
                ["Spin", pitchAnalysis.assessed_characteristics?.spin_rating],
                ["Bounce", pitchAnalysis.assessed_characteristics?.bounce_rating],
                ["Seam", pitchAnalysis.assessed_characteristics?.seam_rating],
              ].map(([lbl, val]) => (
                <div
                  key={String(lbl)}
                  className="rounded-lg border border-slate-800 bg-slate-900/80 py-1.5 px-1"
                >
                  <div className="text-[10px] text-slate-400">{lbl}</div>
                  <div className="font-semibold text-cyan-300 mt-0.5">
                    {val !== null && val !== undefined ? `${val}/10` : "N/A"}
                  </div>
                </div>
              ))}
            </div>
            <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] text-slate-300">
              <div className="rounded bg-slate-950/60 border border-slate-800/80 px-2 py-1">
                <span className="text-[10px] text-slate-400 block">Verified IPL History</span>
                <strong>
                  {pitchAnalysis.verified_historical_stats.matches_recorded} matches
                </strong>{" "}
                • 1st Inn Avg:{" "}
                <strong className="text-white">
                  {pitchAnalysis.verified_historical_stats.avg_first_innings_score ?? "N/A"}
                </strong>
              </div>
              <div className="rounded bg-slate-950/60 border border-slate-800/80 px-2 py-1">
                <span className="text-[10px] text-slate-400 block">Pace vs Spin Econ</span>
                <strong className="text-sky-300">
                  {pitchAnalysis.verified_historical_stats.pace_economy ?? "N/A"}
                </strong>{" "}
                vs{" "}
                <strong className="text-purple-300">
                  {pitchAnalysis.verified_historical_stats.spin_economy ?? "N/A"}
                </strong>
              </div>
            </div>
            <p className="mt-1.5 text-[10px] text-slate-400 leading-snug">
              {pitchAnalysis.deterioration_outlook}
            </p>
          </>
        ) : (
          <p className="text-xs text-slate-400">Loading pitch analysis...</p>
        )}
      </div>
    </div>
  );
}

