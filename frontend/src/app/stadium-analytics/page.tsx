"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import {
  AlertCircle,
  ChevronDown,
  ChevronUp,
  FileDown,
  MapPin,
  Radar,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { stadiumApi } from "@/lib/stadiumApi";
import type {
  BatsmanIntelResponse,
  BowlerIntelResponse,
  BowlingStrategyResponse,
  FieldConfigSaved,
  FielderMarker,
  FieldValidationResponse,
  OpponentWeaknessResponse,
  PitchConditionResponse,
  PlatformConfig,
  PlayerOptionItem,
  StadiumCreatePayload,
  StadiumProfile,
  StrategyMode,
  WeatherIntelligence,
  WindAnalysisResponse,
} from "@/types/stadium";
import WeatherWindPitchBar from "@/components/stadium/WeatherWindPitchBar";
import {
  BatsmanLeftPanel,
  RecommendationsRightPanel,
} from "@/components/stadium/BatsmanBowlerPanels";
import FieldControlsAndAdmin from "@/components/stadium/FieldControlsAndAdmin";

const Stadium3DViewport = dynamic(
  () => import("@/components/stadium/Stadium3DViewport"),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[460px] sm:h-[560px] items-center justify-center rounded-xl border border-cyan-500/20 bg-[#050a14] text-xs text-cyan-300">
        Initializing Interactive 3D Cricket Stadium...
      </div>
    ),
  }
);

export default function StadiumAnalyticsPage() {
  const { user, hasPermission } = useAuth();
  const isAdmin = user?.role === "admin";
  const canRunScenarios = hasPermission("scenarios:run") || isAdmin;
  const canWriteScouting = hasPermission("scouting:write") || isAdmin;

  // Stadium & Telemetry State
  const [stadiums, setStadiums] = useState<StadiumProfile[]>([]);
  const [selectedStadiumId, setSelectedStadiumId] = useState<number | null>(null);
  const [weather, setWeather] = useState<WeatherIntelligence | null>(null);
  const [weatherLoading, setWeatherLoading] = useState(false);
  const [windAnalysis, setWindAnalysis] = useState<WindAnalysisResponse | null>(null);
  const [pitchAnalysis, setPitchAnalysis] = useState<PitchConditionResponse | null>(null);

  // Player & Match Situation State
  const [players, setPlayers] = useState<PlayerOptionItem[]>([]);
  const [strikerId, setStrikerId] = useState<number | null>(null);
  const [nonStrikerId, setNonStrikerId] = useState<number | null>(null);
  const [bowlerId, setBowlerId] = useState<number | null>(null);
  const [batterHand, setBatterHand] = useState<"RHB" | "LHB">("RHB");
  const [bowlerStyle, setBowlerStyle] = useState<string>("right_arm_fast");
  const [deliveryType, setDeliveryType] = useState<string>("outswinger");
  const [bowlingEnd, setBowlingEnd] = useState<"north" | "south">("north");
  const [format, setFormat] = useState<string>("T20");
  const [inningsNumber, setInningsNumber] = useState<number>(1);
  const [overNumber, setOverNumber] = useState<number>(7);
  const [currentScore, setCurrentScore] = useState<number>(54);
  const [wicketsLost, setWicketsLost] = useState<number>(1);
  const [targetScore, setTargetScore] = useState<number | null>(null);
  const [strategyMode, setStrategyMode] = useState<StrategyMode>("balanced");
  const [recentBalls, setRecentBalls] = useState<
    Array<{ runs: number; wicket: boolean }>
  >([]);

  // Detailed Analysis State
  const [batsmanIntel, setBatsmanIntel] = useState<BatsmanIntelResponse | null>(null);
  const [batsmanLoading, setBatsmanLoading] = useState(false);
  const [bowlerIntel, setBowlerIntel] = useState<BowlerIntelResponse | null>(null);
  const [weakness, setWeakness] = useState<OpponentWeaknessResponse | null>(null);
  const [fielders, setFielders] = useState<FielderMarker[]>([]);
  const [validation, setValidation] = useState<FieldValidationResponse | null>(null);
  const [bowlingStrategy, setBowlingStrategy] =
    useState<BowlingStrategyResponse | null>(null);
  const [tacticalSummary, setTacticalSummary] = useState<string>("");
  const [confidenceScore, setConfidenceScore] = useState<number | null>(null);
  const [recommendLoading, setRecommendLoading] = useState(false);
  const [selectedFielderId, setSelectedFielderId] = useState<string | null>(null);

  // Saved & Admin State
  const [savedConfigs, setSavedConfigs] = useState<FieldConfigSaved[]>([]);
  const [compareConfig, setCompareConfig] = useState<FieldConfigSaved | null>(null);
  const [platformConfig, setPlatformConfig] = useState<PlatformConfig | null>(null);

  // UI Banners & Mobile Collapsible Panels
  const [pageError, setPageError] = useState<string | null>(null);
  const [actionToast, setActionToast] = useState<string | null>(null);
  const [mobileShowLeft, setMobileShowLeft] = useState(false);
  const [mobileShowRight, setMobileShowRight] = useState(false);

  const selectedStadium = useMemo(
    () => stadiums.find((s) => s.id === selectedStadiumId) ?? null,
    [stadiums, selectedStadiumId]
  );

  const selectedFielder = useMemo(
    () => fielders.find((f) => f.id === selectedFielderId) ?? null,
    [fielders, selectedFielderId]
  );

  const notify = (msg: string) => {
    setActionToast(msg);
    setTimeout(() => setActionToast(null), 4000);
  };

  // 1. Initial Load: Stadiums, Players, Saved Configs, Admin Platform Settings
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [stList, plList] = await Promise.all([
          stadiumApi.listStadiums(true),
          stadiumApi.searchPlayers("", 35),
        ]);
        if (!active) return;
        setStadiums(stList);
        if (stList.length > 0) {
          setSelectedStadiumId((prev) => prev ?? stList[0].id);
        }
        setPlayers(plList);
        if (plList.length > 0) {
          const defaultBat =
            plList.find((p) => p.role.toLowerCase().includes("bat")) ?? plList[0];
          const defaultBowl =
            plList.find((p) => p.role.toLowerCase().includes("bowl")) ?? plList[0];
          setStrikerId(defaultBat?.id ?? null);
          setBowlerId(defaultBowl?.id ?? null);
        }
      } catch (err) {
        if (!active) return;
        setPageError(
          err instanceof Error ? err.message : "Failed to initialize Stadium Analytics."
        );
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!hasPermission("scouting:read") && !isAdmin) return;
    stadiumApi
      .listSavedConfigs(selectedStadiumId ?? undefined)
      .then(setSavedConfigs)
      .catch(() => {});
  }, [selectedStadiumId, hasPermission, isAdmin]);

  useEffect(() => {
    if (!isAdmin) return;
    stadiumApi.adminGetSettings().then(setPlatformConfig).catch(() => {});
  }, [isAdmin]);

  // 2. Fetch Weather & Pitch Analysis on Stadium / Format Change
  const loadWeather = useCallback(
    async (sid: number, forceRefresh = false) => {
      setWeatherLoading(true);
      try {
        const w = await stadiumApi.getWeather(sid, { forceRefresh });
        setWeather(w);
      } catch {
        setWeather(null);
      } finally {
        setWeatherLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    if (!selectedStadiumId) return;
    void loadWeather(selectedStadiumId, false);
    stadiumApi
      .getPitchAnalysis(selectedStadiumId, format)
      .then(setPitchAnalysis)
      .catch(() => {});
  }, [selectedStadiumId, format, loadWeather]);

  // 3. Fetch Batsman, Bowler & Opponent Weakness Intel
  useEffect(() => {
    if (!strikerId) {
      setBatsmanIntel(null);
      setWeakness(null);
      return;
    }
    setBatsmanLoading(true);
    Promise.all([
      stadiumApi.getBatsmanIntel(strikerId, format),
      stadiumApi.getOpponentWeakness(strikerId, bowlerId),
    ])
      .then(([b, w]) => {
        setBatsmanIntel(b);
        setWeakness(w);
        if (b.batting_hand === "LHB" || b.batting_hand === "RHB") {
          setBatterHand(b.batting_hand);
        }
      })
      .catch(() => {})
      .finally(() => setBatsmanLoading(false));
  }, [strikerId, bowlerId, format]);

  useEffect(() => {
    if (!bowlerId) {
      setBowlerIntel(null);
      return;
    }
    stadiumApi
      .getBowlerIntel(bowlerId, strikerId)
      .then((bw) => {
        setBowlerIntel(bw);
        const s = (bw.bowling_style || "").toLowerCase();
        if (s.includes("wrist") && s.includes("left")) setBowlerStyle("left_arm_wrist_spin");
        else if (s.includes("orthodox")) setBowlerStyle("left_arm_orthodox");
        else if (s.includes("leg") && s.includes("spin")) setBowlerStyle("right_arm_leg_spin");
        else if (s.includes("off")) setBowlerStyle("right_arm_off_spin");
        else if (s.includes("left") && s.includes("fast")) setBowlerStyle("left_arm_fast");
        else if (s.includes("fast")) setBowlerStyle("right_arm_fast");
      })
      .catch(() => {});
  }, [bowlerId, strikerId]);

  // 4. Wind Vector Analysis (Standalone Reactive Check)
  useEffect(() => {
    if (!selectedStadiumId || !canRunScenarios) return;
    stadiumApi
      .analyzeWind({
        stadium_id: selectedStadiumId,
        wind_speed_kmh: weather?.wind_speed_kmh ?? null,
        wind_direction_deg: weather?.wind_direction_deg ?? null,
        humidity_pct: weather?.humidity_pct ?? null,
        cloud_cover_pct: weather?.cloud_cover_pct ?? null,
        bowling_end: bowlingEnd,
        bowler_type: bowlerStyle,
        delivery_type: deliveryType,
      })
      .then(setWindAnalysis)
      .catch(() => {});
  }, [
    selectedStadiumId,
    weather?.wind_speed_kmh,
    weather?.wind_direction_deg,
    weather?.humidity_pct,
    weather?.cloud_cover_pct,
    bowlingEnd,
    bowlerStyle,
    deliveryType,
    canRunScenarios,
  ]);

  // 5. Generate Dynamic 9-Fielder Recommendation & Bowling Strategy
  const runRecommendation = useCallback(
    async (modeOverride?: StrategyMode) => {
      if (!selectedStadiumId || !canRunScenarios) return;
      setRecommendLoading(true);
      setPageError(null);
      try {
        const res = await stadiumApi.recommendField({
          stadium_id: selectedStadiumId,
          format,
          innings_number: inningsNumber,
          striker_id: strikerId,
          non_striker_id: nonStrikerId,
          bowler_id: bowlerId,
          batter_hand: batterHand,
          bowler_style: bowlerStyle,
          bowling_end: bowlingEnd,
          over_number: overNumber,
          current_score: currentScore,
          wickets_lost: wicketsLost,
          target_score: targetScore,
          strategy_mode: modeOverride ?? strategyMode,
          wind_speed_kmh: weather?.wind_speed_kmh ?? null,
          wind_direction_deg: weather?.wind_direction_deg ?? null,
          recent_balls: recentBalls,
        });
        setFielders(res.fielders);
        setValidation(res.validation);
        setBowlingStrategy(res.bowling_strategy);
        setWindAnalysis(res.wind_summary);
        setTacticalSummary(res.tactical_summary);
        setConfidenceScore(res.confidence_score);
      } catch (err) {
        setPageError(
          err instanceof Error ? err.message : "Failed to compute field placement."
        );
      } finally {
        setRecommendLoading(false);
      }
    },
    [
      selectedStadiumId,
      canRunScenarios,
      format,
      inningsNumber,
      strikerId,
      nonStrikerId,
      bowlerId,
      batterHand,
      bowlerStyle,
      bowlingEnd,
      overNumber,
      currentScore,
      wicketsLost,
      targetScore,
      strategyMode,
      weather?.wind_speed_kmh,
      weather?.wind_direction_deg,
      recentBalls,
    ]
  );

  useEffect(() => {
    if (!selectedStadiumId || !canRunScenarios) return;
    if (strategyMode === "custom") return;
    void runRecommendation();
  }, [
    selectedStadiumId,
    format,
    inningsNumber,
    strikerId,
    bowlerId,
    batterHand,
    bowlerStyle,
    bowlingEnd,
    overNumber,
    currentScore,
    wicketsLost,
    targetScore,
    strategyMode,
    recentBalls,
    canRunScenarios,
    runRecommendation,
  ]);

  // 6. Drag-and-Drop Fielder Validation
  const handleMoveFielder = useCallback(
    (id: string, x: number, z: number, commit: boolean) => {
      setStrategyMode("custom");
      setFielders((prev) => {
        const next = prev.map((f) => {
          if (f.id !== id) return f;
          const dist = Math.round(Math.hypot(x, z) * 10) / 10;
          return { ...f, x, z, distance_m: dist };
        });

        if (commit && selectedStadiumId && canRunScenarios) {
          stadiumApi
            .validateField({
              stadium_id: selectedStadiumId,
              format,
              over_number: overNumber,
              bowling_end: bowlingEnd,
              batter_hand: batterHand,
              fielders: next,
            })
            .then((val) => {
              setValidation(val);
              const badIds = new Set(
                val.violations.flatMap((v) => v.affected_fielder_ids)
              );
              setFielders((curr) =>
                curr.map((f) => ({
                  ...f,
                  is_valid: !badIds.has(f.id),
                  violation_reason: badIds.has(f.id)
                    ? val.violations.find((v) =>
                        v.affected_fielder_ids.includes(f.id)
                      )?.message ?? null
                    : null,
                }))
              );
            })
            .catch(() => {});
        }
        return next;
      });
    },
    [selectedStadiumId, canRunScenarios, format, overNumber, bowlingEnd, batterHand]
  );

  const handleSearchPlayers = async (q: string) => {
    try {
      const list = await stadiumApi.searchPlayers(q, 35);
      setPlayers(list);
    } catch {
      // ignore transient typing search error
    }
  };

  const handleSaveConfig = async (name: string) => {
    if (!selectedStadiumId || !validation) return;
    try {
      const saved = await stadiumApi.saveFieldConfig(
        {
          name,
          stadium_id: selectedStadiumId,
          format,
          strategy_mode: strategyMode,
          rule_code: validation.rule_applied.code,
          batter_id: strikerId,
          bowler_id: bowlerId,
          bowling_end: bowlingEnd,
          innings_number: inningsNumber,
          over_number: overNumber,
          current_score: currentScore,
          wickets_lost: wicketsLost,
          target_score: targetScore,
          fielders,
          tactical_summary: tacticalSummary,
        },
        batterHand
      );
      setSavedConfigs((prev) => [saved, ...prev]);
      notify(`Saved field configuration "${saved.name}".`);
    } catch (err) {
      setPageError(
        err instanceof Error ? err.message : "Failed to save field setup."
      );
    }
  };

  const handleExportReport = () => {
    const payload = {
      generated_at: new Date().toISOString(),
      stadium: selectedStadium,
      weather,
      wind_analysis: windAnalysis,
      pitch_analysis: pitchAnalysis,
      match_situation: {
        format,
        innings_number: inningsNumber,
        over_number: overNumber,
        score: `${currentScore}/${wicketsLost}`,
        target: targetScore,
        strategy_mode: strategyMode,
      },
      striker: batsmanIntel,
      bowler: bowlerIntel,
      opponent_weaknesses: weakness,
      field_placement: fielders,
      validation,
      bowling_strategy: bowlingStrategy,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `superscout-${selectedStadium?.code || "tactical"}-plan.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="min-h-screen bg-[#060b16] text-slate-100 p-3 sm:p-5 space-y-4">
      {/* Header & Stadium Selector */}
      <header className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 rounded-xl border border-cyan-500/25 bg-gradient-to-r from-[#091224] via-[#0c1630] to-[#111530] p-4 shadow-xl">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <Radar className="h-5 w-5 text-cyan-400" />
            <h1 className="text-lg sm:text-xl font-bold tracking-tight text-white">
              AI Stadium Intelligence & Dynamic Field Placement
            </h1>
          </div>
          <p className="text-xs text-slate-400">
            Interactive 3D Tactical Ground • Weather & Wind Aerodynamics • Real PostgreSQL Player Matchups • MCC & Competition Law Validation
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-950/90 px-2.5 py-1.5">
            <MapPin className="h-4 w-4 text-cyan-400 shrink-0" />
            <select
              aria-label="Select Stadium"
              value={selectedStadiumId ?? ""}
              onChange={(e) => setSelectedStadiumId(Number(e.target.value))}
              className="bg-transparent text-xs sm:text-sm font-semibold text-white focus:outline-none max-w-[230px]"
            >
              {stadiums.map((s) => (
                <option key={s.id} value={s.id} className="bg-slate-900">
                  {s.name} ({s.city}, {s.country})
                </option>
              ))}
            </select>
          </div>

          {selectedStadium && (
            <span
              className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-medium ${
                selectedStadium.dimensions_verified
                  ? "border-emerald-500/40 bg-emerald-950/50 text-emerald-300"
                  : "border-slate-700 bg-slate-900/90 text-slate-300"
              }`}
            >
              {selectedStadium.dimensions_verified
                ? "Verified Dimensions"
                : "Ref 70m Oval (Dimensions Unverified)"}
            </span>
          )}

          <button
            type="button"
            onClick={handleExportReport}
            className="inline-flex items-center gap-1.5 rounded-lg border border-purple-500/40 bg-purple-950/60 px-3 py-1.5 text-xs font-semibold text-purple-200 hover:bg-purple-900/70"
          >
            <FileDown className="h-3.5 w-3.5" /> Export Plan
          </button>
        </div>
      </header>

      {/* Error / Action Toast / Read-Only Notice */}
      {pageError && (
        <div className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-950/50 px-3.5 py-2 text-xs text-rose-200">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{pageError}</span>
        </div>
      )}
      {actionToast && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/50 px-3.5 py-2 text-xs text-emerald-200">
          {actionToast}
        </div>
      )}
      {!canRunScenarios && (
        <div className="rounded-lg border border-amber-500/35 bg-amber-950/35 px-3.5 py-2 text-xs text-amber-200">
          Read-only view active: Scenario recalculation requires Scout, Analyst, or Admin role.
        </div>
      )}

      {/* Top Weather, Wind & Pitch Strip */}
      <WeatherWindPitchBar
        stadium={selectedStadium}
        weather={weather}
        weatherLoading={weatherLoading}
        onRefreshWeather={() => {
          if (selectedStadiumId) void loadWeather(selectedStadiumId, true);
        }}
        windAnalysis={windAnalysis}
        bowlingEnd={bowlingEnd}
        onChangeBowlingEnd={setBowlingEnd}
        deliveryType={deliveryType}
        onChangeDeliveryType={setDeliveryType}
        pitchAnalysis={pitchAnalysis}
      />

      {/* Mobile Collapsible Panel Buttons */}
      <div className="grid grid-cols-2 gap-2 lg:hidden">
        <button
          type="button"
          onClick={() => setMobileShowLeft((v) => !v)}
          className="flex items-center justify-between rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-semibold text-cyan-200"
        >
          Batsman Stats
          {mobileShowLeft ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>
        <button
          type="button"
          onClick={() => setMobileShowRight((v) => !v)}
          className="flex items-center justify-between rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-semibold text-purple-200"
        >
          AI Bowling Plan
          {mobileShowRight ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>
      </div>

      {/* Main 3-Column Tactical Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5 items-start">
        <aside
          className={`lg:col-span-3 ${
            mobileShowLeft ? "block" : "hidden lg:block"
          }`}
        >
          <BatsmanLeftPanel
            players={players}
            strikerId={strikerId}
            nonStrikerId={nonStrikerId}
            onSelectStriker={setStrikerId}
            onSelectNonStriker={setNonStrikerId}
            onSearchPlayers={handleSearchPlayers}
            batterHand={batterHand}
            onChangeBatterHand={setBatterHand}
            batsmanIntel={batsmanIntel}
            loading={batsmanLoading}
          />
        </aside>

        <section className="lg:col-span-6">
          <Stadium3DViewport
            stadium={selectedStadium}
            fielders={fielders}
            compareFielders={compareConfig?.fielders ?? null}
            selectedFielderId={selectedFielderId}
            onSelectFielder={setSelectedFielderId}
            onMoveFielder={handleMoveFielder}
            bowlingEnd={bowlingEnd}
            batterHand={batterHand}
            windSpeedKmh={weather?.wind_speed_kmh ?? null}
            windDirectionDeg={weather?.wind_direction_deg ?? null}
            estimatedZones={batsmanIntel?.estimated_zones ?? []}
            primaryDelivery={bowlingStrategy?.primary_delivery ?? deliveryType}
            isLegal={validation?.is_legal ?? true}
          />
        </section>

        <aside
          className={`lg:col-span-3 ${
            mobileShowRight ? "block" : "hidden lg:block"
          }`}
        >
          <RecommendationsRightPanel
            players={players}
            bowlerId={bowlerId}
            onSelectBowler={setBowlerId}
            bowlerStyle={bowlerStyle}
            onChangeBowlerStyle={setBowlerStyle}
            bowlerIntel={bowlerIntel}
            weakness={weakness}
            bowlingStrategy={bowlingStrategy}
            windSummary={windAnalysis}
            tacticalSummary={tacticalSummary}
            confidenceScore={confidenceScore}
            selectedFielder={selectedFielder}
            loading={recommendLoading}
          />
        </aside>
      </div>

      {/* Bottom Strategy Controls, Live Adapter, Rule Compliance, Saved & Admin */}
      <FieldControlsAndAdmin
        stadium={selectedStadium}
        stadiums={stadiums}
        format={format}
        onChangeFormat={setFormat}
        overNumber={overNumber}
        onChangeOverNumber={setOverNumber}
        inningsNumber={inningsNumber}
        onChangeInningsNumber={setInningsNumber}
        currentScore={currentScore}
        onChangeCurrentScore={setCurrentScore}
        wicketsLost={wicketsLost}
        onChangeWicketsLost={setWicketsLost}
        targetScore={targetScore}
        onChangeTargetScore={setTargetScore}
        strategyMode={strategyMode}
        onChangeStrategyMode={(mode) => {
          setStrategyMode(mode);
          void runRecommendation(mode);
        }}
        validation={validation}
        fielders={fielders}
        onFixIllegal={() => {
          if (validation?.corrected_fielders && selectedStadiumId) {
            const fixed = validation.corrected_fielders;
            setFielders(fixed);
            void stadiumApi
              .validateField({
                stadium_id: selectedStadiumId,
                format,
                over_number: overNumber,
                bowling_end: bowlingEnd,
                batter_hand: batterHand,
                fielders: fixed,
              })
              .then(setValidation);
            notify("Applied legal rule-compliant fielder adjustment.");
          }
        }}
        onResetAi={() => {
          const mode = strategyMode === "custom" ? "balanced" : strategyMode;
          setStrategyMode(mode);
          void runRecommendation(mode);
        }}
        recentBalls={recentBalls}
        onLogBall={(runs, wicket) => {
          setRecentBalls((prev) => [...prev.slice(-11), { runs, wicket }]);
          setCurrentScore((s) => s + runs);
          if (wicket) setWicketsLost((w) => Math.min(10, w + 1));
        }}
        onClearBalls={() => setRecentBalls([])}
        savedConfigs={savedConfigs}
        canWriteScouting={canWriteScouting}
        isAdmin={isAdmin}
        onSaveConfig={handleSaveConfig}
        onLoadConfig={(cfg) => {
          setStrategyMode("custom");
          setFielders(cfg.fielders);
          if (selectedStadiumId) {
            void stadiumApi
              .validateField({
                stadium_id: selectedStadiumId,
                format: cfg.format,
                over_number: cfg.over_number,
                rule_code: cfg.rule_code,
                bowling_end: (cfg.bowling_end as "north" | "south") || "north",
                batter_hand: batterHand,
                fielders: cfg.fielders,
              })
              .then(setValidation);
          }
          notify(`Loaded field "${cfg.name}".`);
        }}
        onDeleteConfig={async (id) => {
          await stadiumApi.deleteSavedConfig(id);
          setSavedConfigs((prev) => prev.filter((c) => c.id !== id));
          if (compareConfig?.id === id) setCompareConfig(null);
          notify("Deleted saved field configuration.");
        }}
        compareConfigId={compareConfig?.id ?? null}
        onToggleCompare={setCompareConfig}
        platformConfig={platformConfig}
        onUpdatePlatformConfig={async (patch) => {
          const updated = await stadiumApi.adminUpdateSettings(patch);
          setPlatformConfig(updated);
          if (selectedStadiumId) void loadWeather(selectedStadiumId, true);
          notify("Updated platform provider settings.");
        }}
        onCreateStadium={async (payload: StadiumCreatePayload) => {
          const created = await stadiumApi.adminCreateStadium(payload);
          setStadiums((prev) => [...prev, created]);
          setSelectedStadiumId(created.id);
          notify(`Registered stadium "${created.name}".`);
        }}
        onUpdateStadium={async (sid, patch) => {
          const updated = await stadiumApi.adminUpdateStadium(sid, patch);
          setStadiums((prev) => prev.map((s) => (s.id === sid ? updated : s)));
          notify(`Updated dimensions for ${updated.name}.`);
        }}
      />
    </div>
  );
}

