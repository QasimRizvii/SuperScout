"use client";

import React, { Component, ComponentRef, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import { Html, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import {
  Camera,
  Compass,
  Download,
  Eye,
  Flame,
  Layers,
  Move,
  RotateCcw,
  Wind,
} from "lucide-react";
import type {
  FielderMarker,
  ScoringZoneEstimate,
  StadiumProfile,
} from "@/types/stadium";

export type CameraPreset = "broadcast" | "top" | "bowler" | "angled";

interface Stadium3DViewportProps {
  stadium: StadiumProfile | null;
  fielders: FielderMarker[];
  compareFielders?: FielderMarker[] | null;
  selectedFielderId: string | null;
  onSelectFielder: (id: string | null) => void;
  onMoveFielder: (id: string, x: number, z: number, commit: boolean) => void;
  bowlingEnd: "north" | "south";
  batterHand: "RHB" | "LHB";
  windSpeedKmh: number | null;
  windDirectionDeg: number | null;
  estimatedZones: ScoringZoneEstimate[];
  primaryDelivery?: string | null;
  isLegal: boolean;
}

class WebGLErrorBoundary extends Component<
  { fallback: React.ReactNode; children: React.ReactNode },
  { hasError: boolean }
> {
  constructor(props: { fallback: React.ReactNode; children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError(): { hasError: boolean } {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

function getBoundaryRadii(stadium: StadiumProfile | null): {
  rx: number;
  rz: number;
  verified: boolean;
} {
  if (!stadium) return { rx: 68, rz: 74, verified: false };
  const sq = [stadium.boundary_square_off_m, stadium.boundary_square_leg_m].filter(
    (v): v is number => typeof v === "number" && v > 0
  );
  const rx = sq.length > 0 ? sq.reduce((a, b) => a + b, 0) / sq.length : 68;
  const rz =
    typeof stadium.boundary_straight_m === "number" && stadium.boundary_straight_m > 0
      ? stadium.boundary_straight_m
      : 74;
  return { rx, rz, verified: Boolean(stadium.dimensions_verified) };
}

function build30YardOvalPoints(y = 0.06): [number, number, number][] {
  const pts: [number, number, number][] = [];
  const r = 27.432;
  const halfPitch = 10.06;
  const segs = 28;
  // Top semi-circle centered at (0, +10.06)
  for (let i = 0; i <= segs; i++) {
    const a = (i / segs) * Math.PI;
    pts.push([Math.cos(a) * r, y, halfPitch + Math.sin(a) * r]);
  }
  // Bottom semi-circle centered at (0, -10.06)
  for (let i = 0; i <= segs; i++) {
    const a = Math.PI + (i / segs) * Math.PI;
    pts.push([Math.cos(a) * r, y, -halfPitch + Math.sin(a) * r]);
  }
  pts.push(pts[0]);
  return pts;
}

function buildEllipsePoints(
  rx: number,
  rz: number,
  y = 0.08,
  segments = 96
): [number, number, number][] {
  const pts: [number, number, number][] = [];
  for (let i = 0; i <= segments; i++) {
    const t = (i / segments) * Math.PI * 2;
    pts.push([Math.cos(t) * rx, y, Math.sin(t) * rz]);
  }
  return pts;
}

function CameraRig({
  preset,
  presetTrigger,
  bowlingEnd,
  controlsRef,
}: {
  preset: CameraPreset;
  presetTrigger: number;
  bowlingEnd: "north" | "south";
  controlsRef: React.RefObject<ComponentRef<typeof OrbitControls> | null>;
}) {
  const { camera } = useThree();
  const targetPos = useRef(new THREE.Vector3(0, 72, 92));
  const lookAtTarget = useRef(new THREE.Vector3(0, 0, 0));
  const animating = useRef(false);

  useEffect(() => {
    if (preset === "top") {
      targetPos.current.set(0, 148, 0.01);
      lookAtTarget.current.set(0, 0, 0);
    } else if (preset === "bowler") {
      const zSign = bowlingEnd === "north" ? -1 : 1;
      targetPos.current.set(3, 12, zSign * 42);
      lookAtTarget.current.set(0, 1.5, -zSign * 10);
    } else if (preset === "angled") {
      targetPos.current.set(78, 44, 64);
      lookAtTarget.current.set(0, 0, 0);
    } else {
      targetPos.current.set(0, 72, 94);
      lookAtTarget.current.set(0, 0, 0);
    }
    animating.current = true;
  }, [preset, presetTrigger, bowlingEnd]);

  useFrame((_, delta) => {
    if (!animating.current) return;
    const step = Math.min(1, delta * 5.5);
    camera.position.lerp(targetPos.current, step);
    if (controlsRef.current) {
      controlsRef.current.target.lerp(lookAtTarget.current, step);
      controlsRef.current.update();
    } else {
      camera.lookAt(lookAtTarget.current);
    }
    if (camera.position.distanceTo(targetPos.current) < 0.35) {
      animating.current = false;
    }
  });

  return null;
}

function AnimatedWindArrows({
  windSpeedKmh,
  windDirectionDeg,
  pitchOrientationDeg,
}: {
  windSpeedKmh: number;
  windDirectionDeg: number;
  pitchOrientationDeg: number;
}) {
  const groupRef = useRef<THREE.Group>(null);
  // Relative wind travel angle in XZ local pitch space
  const travelAngleRad = useMemo(() => {
    const relFrom = ((windDirectionDeg - pitchOrientationDeg + 360) % 360);
    const travelTo = (relFrom + 180) % 360;
    return (travelTo * Math.PI) / 180;
  }, [windDirectionDeg, pitchOrientationDeg]);

  const dirX = Math.sin(travelAngleRad);
  const dirZ = -Math.cos(travelAngleRad);

  useFrame(({ clock }) => {
    if (!groupRef.current) return;
    const speedFactor = Math.max(0.35, Math.min(2.4, windSpeedKmh / 16));
    const phase = (clock.getElapsedTime() * speedFactor) % 1;
    groupRef.current.children.forEach((child, idx) => {
      const offset = ((phase + idx * 0.25) % 1 - 0.5) * 44;
      const lane = (idx - 1.5) * 20;
      const perpX = -dirZ;
      const perpZ = dirX;
      child.position.set(
        lane * perpX + dirX * offset,
        8.5,
        lane * perpZ + dirZ * offset
      );
    });
  });

  return (
    <group ref={groupRef}>
      {[0, 1, 2, 3].map((i) => (
        <group
          key={i}
          rotation={[0, -travelAngleRad, 0]}
        >
          <mesh rotation={[-Math.PI / 2, 0, 0]}>
            <coneGeometry args={[1.6, 5.5, 6]} />
            <meshStandardMaterial
              color="#22d3ee"
              emissive="#06b6d4"
              emissiveIntensity={0.8}
              transparent
              opacity={0.78}
            />
          </mesh>
        </group>
      ))}
    </group>
  );
}

function BallTrajectoryArc({
  bowlingEnd,
  primaryDelivery,
}: {
  bowlingEnd: "north" | "south";
  primaryDelivery?: string | null;
}) {
  const points = useMemo(() => {
    const startZ = bowlingEnd === "north" ? -11.2 : 11.2;
    const endZ = bowlingEnd === "north" ? 9.0 : -9.0;
    const bounceZ = bowlingEnd === "north" ? 3.8 : -3.8;
    const label = (primaryDelivery || "").toLowerCase();
    const lateralCurve = label.includes("outswing")
      ? 0.45
      : label.includes("inswing")
      ? -0.45
      : label.includes("leg")
      ? -0.35
      : 0.2;

    const pts: [number, number, number][] = [];
    for (let i = 0; i <= 28; i++) {
      const t = i / 28;
      const z = THREE.MathUtils.lerp(startZ, endZ, t);
      let y = 0.1;
      if (t < 0.72) {
        const u = t / 0.72;
        y = (1 - u) * 2.05 + Math.sin(u * Math.PI) * 0.45;
      } else {
        const u = (t - 0.72) / 0.28;
        y = 0.08 + Math.sin(u * Math.PI * 0.65) * 0.95;
      }
      const x =
        t < 0.72
          ? Math.sin((t / 0.72) * Math.PI * 0.5) * lateralCurve * 0.55
          : lateralCurve * 0.55 + ((t - 0.72) / 0.28) * lateralCurve * 0.75;
      pts.push([x, Math.max(0.06, y), z]);
      void bounceZ;
    }
    return pts;
  }, [bowlingEnd, primaryDelivery]);

  return (
    <Line
      points={points}
      color="#38bdf8"
      lineWidth={2.5}
      dashed={false}
    />
  );
}

function StadiumArchitecture({
  rx,
  rz,
  variant,
}: {
  rx: number;
  rz: number;
  variant: string;
}) {
  const outerRx = rx + 14;
  const outerRz = rz + 14;
  const tierHeight = variant === "historic_pavilion" ? 10 : variant === "open_bank" ? 6 : 15;
  const ringPts = useMemo(
    () => buildEllipsePoints(outerRx + 5, outerRz + 5, tierHeight, 64),
    [outerRx, outerRz, tierHeight]
  );

  const towerPositions: [number, number][] = [
    [-outerRx * 0.78, -outerRz * 0.78],
    [outerRx * 0.78, -outerRz * 0.78],
    [-outerRx * 0.78, outerRz * 0.78],
    [outerRx * 0.78, outerRz * 0.78],
  ];

  return (
    <group>
      {/* Stadium perimeter embankment */}
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, -0.35, 0]}
        scale={[outerRx / outerRz, 1, 1]}
      >
        <ringGeometry args={[outerRz - 7, outerRz + 8, 72]} />
        <meshStandardMaterial color="#0f172a" roughness={0.9} metalness={0.15} />
      </mesh>
      {/* Lower bowl seating tier */}
      <mesh
        position={[0, tierHeight * 0.35, 0]}
        scale={[outerRx / outerRz, 1, 1]}
      >
        <cylinderGeometry args={[outerRz + 7, outerRz - 2, tierHeight * 0.7, 64, 1, true]} />
        <meshStandardMaterial
          color="#172554"
          side={THREE.DoubleSide}
          roughness={0.85}
          metalness={0.2}
          transparent
          opacity={0.72}
        />
      </mesh>
      {/* Upper roof / halo rim */}
      <Line points={ringPts} color="#1d4ed8" lineWidth={1.6} />

      {/* 4 Floodlight Towers */}
      {towerPositions.map(([tx, tz], idx) => (
        <group key={idx} position={[tx, 0, tz]}>
          <mesh position={[0, 17, 0]}>
            <cylinderGeometry args={[0.45, 0.75, 34, 8]} />
            <meshStandardMaterial color="#334155" metalness={0.6} roughness={0.4} />
          </mesh>
          <mesh
            position={[0, 34.2, 0]}
            rotation={[0.35, Math.atan2(-tx, -tz), 0]}
          >
            <boxGeometry args={[5.5, 2.8, 0.8]} />
            <meshStandardMaterial
              color="#e0f2fe"
              emissive="#38bdf8"
              emissiveIntensity={1.2}
            />
          </mesh>
        </group>
      ))}
    </group>
  );
}

function HeatSectorOverlay({
  zones,
  rx,
  rz,
  bowlingEnd,
  batterHand,
}: {
  zones: ScoringZoneEstimate[];
  rx: number;
  rz: number;
  bowlingEnd: "north" | "south";
  batterHand: "RHB" | "LHB";
}) {
  const sectors = useMemo(() => {
    const topZones = zones.slice(0, 6);
    return topZones.map((z) => {
      // Backend convention: 0 behind wicket -> 90 square off -> 180 straight -> 270 square leg
      let angleDeg = z.angle_center_deg;
      if (batterHand === "LHB") {
        angleDeg = (360 - angleDeg) % 360;
      }
      if (bowlingEnd === "south") {
        angleDeg = (angleDeg + 180) % 360;
      }
      // Map cricket angle_deg (0 = +Z behind striker) onto XZ mesh angle
      const centerRad = (angleDeg * Math.PI) / 180;
      const span = (42 * Math.PI) / 180;
      const inner = 18;
      const outer = Math.min(rx, rz) * 0.94;
      const shape = new THREE.Shape();
      const segs = 14;
      for (let i = 0; i <= segs; i++) {
        const a = centerRad - span / 2 + (i / segs) * span;
        const px = Math.sin(a) * outer;
        const py = Math.cos(a) * outer;
        if (i === 0) shape.moveTo(px, py);
        else shape.lineTo(px, py);
      }
      for (let i = segs; i >= 0; i--) {
        const a = centerRad - span / 2 + (i / segs) * span;
        shape.lineTo(Math.sin(a) * inner, Math.cos(a) * inner);
      }
      shape.closePath();

      const color = z.is_boundary_zone
        ? "#a855f7"
        : z.tendency_score >= 60
        ? "#06b6d4"
        : "#3b82f6";
      const opacity = Math.min(0.42, Math.max(0.14, z.tendency_score / 220));
      return { key: z.zone, shape, color, opacity, score: z.tendency_score };
    });
  }, [zones, rx, rz, bowlingEnd, batterHand]);

  return (
    <group position={[0, 0.05, 0]}>
      {sectors.map((s) => (
        <mesh key={s.key} rotation={[-Math.PI / 2, 0, 0]}>
          <shapeGeometry args={[s.shape]} />
          <meshBasicMaterial
            color={s.color}
            transparent
            opacity={s.opacity}
            depthWrite={false}
          />
        </mesh>
      ))}
    </group>
  );
}

function CricketScene({
  stadium,
  fielders,
  compareFielders,
  selectedFielderId,
  onSelectFielder,
  onMoveFielder,
  bowlingEnd,
  batterHand,
  windSpeedKmh,
  windDirectionDeg,
  estimatedZones,
  primaryDelivery,
  showHeatmap,
  showZones,
  showWind,
  showLabels,
  preset,
  presetTrigger,
}: Omit<Stadium3DViewportProps, "isLegal"> & {
  showHeatmap: boolean;
  showZones: boolean;
  showWind: boolean;
  showLabels: boolean;
  preset: CameraPreset;
  presetTrigger: number;
}) {
  const controlsRef = useRef<ComponentRef<typeof OrbitControls> | null>(null);
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const { rx, rz, verified } = getBoundaryRadii(stadium);

  const circle30Pts = useMemo(() => build30YardOvalPoints(0.08), []);
  const boundaryPts = useMemo(() => buildEllipsePoints(rx, rz, 0.14), [rx, rz]);

  const handlePlanePointerMove = useCallback(
    (e: ThreeEvent<PointerEvent>) => {
      if (!draggingId) return;
      e.stopPropagation();
      const clampedX = Math.max(-rx - 3, Math.min(rx + 3, e.point.x));
      const clampedZ = Math.max(-rz - 3, Math.min(rz + 3, e.point.z));
      onMoveFielder(
        draggingId,
        Math.round(clampedX * 10) / 10,
        Math.round(clampedZ * 10) / 10,
        false
      );
    },
    [draggingId, rx, rz, onMoveFielder]
  );

  const handlePlanePointerUp = useCallback(
    (e: ThreeEvent<PointerEvent>) => {
      if (!draggingId) return;
      e.stopPropagation();
      const clampedX = Math.max(-rx - 3, Math.min(rx + 3, e.point.x));
      const clampedZ = Math.max(-rz - 3, Math.min(rz + 3, e.point.z));
      onMoveFielder(
        draggingId,
        Math.round(clampedX * 10) / 10,
        Math.round(clampedZ * 10) / 10,
        true
      );
      setDraggingId(null);
    },
    [draggingId, rx, rz, onMoveFielder]
  );

  const strikerZ = bowlingEnd === "north" ? 8.84 : -8.84;
  const nonStrikerZ = -strikerZ;
  const keeperZ = bowlingEnd === "north" ? 13.4 : -13.4;
  const bowlerZ = bowlingEnd === "north" ? -11.5 : 11.5;

  return (
    <>
      <color attach="background" args={["#050a14"]} />
      <fog attach="fog" args={["#050a14", 180, 340]} />
      <ambientLight intensity={0.65} />
      <directionalLight position={[55, 95, 45]} intensity={1.15} color="#e0f2fe" />
      <directionalLight position={[-60, 70, -50]} intensity={0.5} color="#818cf8" />

      <OrbitControls
        ref={controlsRef}
        enabled={!draggingId}
        enableDamping
        dampingFactor={0.08}
        minDistance={22}
        maxDistance={195}
        maxPolarAngle={Math.PI / 2 - 0.05}
      />
      <CameraRig
        preset={preset}
        presetTrigger={presetTrigger}
        bowlingEnd={bowlingEnd}
        controlsRef={controlsRef}
      />

      {/* Interactive Ground Drag Plane */}
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, 0, 0]}
        onPointerMove={handlePlanePointerMove}
        onPointerUp={handlePlanePointerUp}
        onClick={() => {
          if (!draggingId) onSelectFielder(null);
        }}
      >
        <planeGeometry args={[280, 280]} />
        <meshBasicMaterial transparent opacity={0} depthWrite={false} />
      </mesh>

      {/* Outer Outfield Turf */}
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, -0.04, 0]}
        scale={[rx / rz, 1, 1]}
      >
        <circleGeometry args={[rz + 5, 80]} />
        <meshStandardMaterial color="#0b3b24" roughness={0.95} />
      </mesh>
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, -0.02, 0]}
        scale={[rx / rz, 1, 1]}
      >
        <circleGeometry args={[rz, 80]} />
        <meshStandardMaterial color="#0f4d2f" roughness={0.92} />
      </mesh>
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, -0.01, 0]}
        scale={[rx / rz, 1, 1]}
      >
        <circleGeometry args={[rz * 0.68, 64]} />
        <meshStandardMaterial color="#135d39" roughness={0.92} />
      </mesh>

      {/* Stadium Bowl + Floodlights */}
      <StadiumArchitecture
        rx={rx}
        rz={rz}
        variant={stadium?.model_variant || "international_bowl"}
      />

      {/* Central Pitch & Creases */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, 0]}>
        <planeGeometry args={[3.05, 22.56]} />
        <meshStandardMaterial color="#b59469" roughness={0.9} />
      </mesh>
      {[-10.06, 10.06].map((zPos) => (
        <group key={zPos} position={[0, 0.36, zPos]}>
          {[-0.1, 0, 0.1].map((xOff) => (
            <mesh key={xOff} position={[xOff, 0, 0]}>
              <cylinderGeometry args={[0.025, 0.025, 0.71, 6]} />
              <meshStandardMaterial color="#fef08a" />
            </mesh>
          ))}
        </group>
      ))}
      <Line points={[[-1.83, 0.05, 8.84], [1.83, 0.05, 8.84]]} color="#f8fafc" lineWidth={1.5} />
      <Line points={[[-1.83, 0.05, -8.84], [1.83, 0.05, -8.84]]} color="#f8fafc" lineWidth={1.5} />

      {/* 30-yard Oval & Boundary Rope */}
      <Line points={circle30Pts} color="#e2e8f0" lineWidth={1.8} dashed dashSize={2} gapSize={1} />
      <Line points={boundaryPts} color="#38bdf8" lineWidth={3} />

      {/* Boundary Distance Labels */}
      {showZones && (
        <>
          <Html position={[0, 1.5, rz + 3]} center>
            <span className="rounded bg-slate-950/90 px-1.5 py-0.5 text-[10px] font-mono text-cyan-300 border border-cyan-500/40 whitespace-nowrap">
              {stadium?.south_end_name || "South"} • {verified && stadium?.boundary_straight_m ? `${stadium.boundary_straight_m}m` : `Ref ~${rz}m`}
            </span>
          </Html>
          <Html position={[0, 1.5, -rz - 3]} center>
            <span className="rounded bg-slate-950/90 px-1.5 py-0.5 text-[10px] font-mono text-cyan-300 border border-cyan-500/40 whitespace-nowrap">
              {stadium?.north_end_name || "North"} • {verified && stadium?.boundary_straight_m ? `${stadium.boundary_straight_m}m` : `Ref ~${rz}m`}
            </span>
          </Html>
          <Html position={[rx + 4, 1.5, 0]} center>
            <span className="rounded bg-slate-950/90 px-1.5 py-0.5 text-[10px] font-mono text-sky-300 border border-sky-500/40 whitespace-nowrap">
              {verified && stadium?.boundary_square_off_m ? `${stadium.boundary_square_off_m}m` : `Ref ~${Math.round(rx)}m`}
            </span>
          </Html>
          <Html position={[-rx - 4, 1.5, 0]} center>
            <span className="rounded bg-slate-950/90 px-1.5 py-0.5 text-[10px] font-mono text-sky-300 border border-sky-500/40 whitespace-nowrap">
              {verified && stadium?.boundary_square_leg_m ? `${stadium.boundary_square_leg_m}m` : `Ref ~${Math.round(rx)}m`}
            </span>
          </Html>
        </>
      )}

      {/* Shot Tendency Heatmap Sectors */}
      {showHeatmap && estimatedZones.length > 0 && (
        <HeatSectorOverlay
          zones={estimatedZones}
          rx={rx}
          rz={rz}
          bowlingEnd={bowlingEnd}
          batterHand={batterHand}
        />
      )}

      {/* Animated Wind Vectors */}
      {showWind && windSpeedKmh !== null && windDirectionDeg !== null && (
        <AnimatedWindArrows
          windSpeedKmh={windSpeedKmh}
          windDirectionDeg={windDirectionDeg}
          pitchOrientationDeg={stadium?.pitch_orientation_deg || 0}
        />
      )}

      {/* Ball Trajectory Arc */}
      <BallTrajectoryArc bowlingEnd={bowlingEnd} primaryDelivery={primaryDelivery} />

      {/* Striker, Non-Striker, Wicketkeeper, Bowler */}
      <group position={[batterHand === "RHB" ? -0.45 : 0.45, 0.9, strikerZ]}>
        <mesh>
          <capsuleGeometry args={[0.45, 1.1, 4, 8]} />
          <meshStandardMaterial color="#f8fafc" emissive="#38bdf8" emissiveIntensity={0.4} />
        </mesh>
        {showLabels && (
          <Html position={[0, 1.8, 0]} center>
            <span className="rounded bg-slate-950/90 px-1.5 py-0.5 text-[10px] font-semibold text-white border border-slate-600 whitespace-nowrap">
              Striker ({batterHand})
            </span>
          </Html>
        )}
      </group>

      <mesh position={[0.6, 0.85, nonStrikerZ]}>
        <capsuleGeometry args={[0.4, 1.0, 4, 8]} />
        <meshStandardMaterial color="#94a3b8" />
      </mesh>

      <group position={[0, 0.85, keeperZ]}>
        <mesh>
          <capsuleGeometry args={[0.42, 0.95, 4, 8]} />
          <meshStandardMaterial color="#fbbf24" emissive="#d97706" emissiveIntensity={0.35} />
        </mesh>
        {showLabels && (
          <Html position={[0, 1.6, 0]} center>
            <span className="rounded bg-amber-950/90 px-1 py-0.5 text-[9px] font-medium text-amber-200 border border-amber-500/40 whitespace-nowrap">
              WK
            </span>
          </Html>
        )}
      </group>

      <group position={[0, 0.9, bowlerZ]}>
        <mesh>
          <capsuleGeometry args={[0.44, 1.05, 4, 8]} />
          <meshStandardMaterial color="#22d3ee" emissive="#0891b2" emissiveIntensity={0.6} />
        </mesh>
        {showLabels && (
          <Html position={[0, 1.7, 0]} center>
            <span className="rounded bg-cyan-950/90 px-1 py-0.5 text-[9px] font-medium text-cyan-200 border border-cyan-500/40 whitespace-nowrap">
              Bowler
            </span>
          </Html>
        )}
      </group>

      {/* Comparison Ghost Fielders (optional overlay) */}
      {compareFielders?.map((cf) => (
        <mesh key={`cmp-${cf.id}`} position={[cf.x, 0.5, cf.z]}>
          <sphereGeometry args={[0.85, 12, 12]} />
          <meshStandardMaterial color="#c084fc" transparent opacity={0.45} wireframe />
        </mesh>
      ))}

      {/* 9 Interactive Draggable Fielders */}
      {fielders.map((f) => {
        const isSelected = f.id === selectedFielderId;
        const isInvalid = !f.is_valid;
        const pinColor = isInvalid ? "#fb7185" : isSelected ? "#c084fc" : "#06b6d4";
        return (
          <group
            key={f.id}
            position={[f.x, 0, f.z]}
            onPointerDown={(e) => {
              e.stopPropagation();
              onSelectFielder(f.id);
              setDraggingId(f.id);
            }}
            onClick={(e) => {
              e.stopPropagation();
              onSelectFielder(f.id);
            }}
          >
            {/* Selection / Validity Base Ring */}
            <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.12, 0]}>
              <ringGeometry args={[1.45, isSelected || isInvalid ? 2.4 : 1.95, 24]} />
              <meshBasicMaterial color={pinColor} side={THREE.DoubleSide} />
            </mesh>
            {/* Fielder Marker Pawn */}
            <mesh position={[0, 1.25, 0]}>
              <cylinderGeometry args={[0.65, 0.95, 2.2, 12]} />
              <meshStandardMaterial
                color={pinColor}
                emissive={pinColor}
                emissiveIntensity={isSelected || isInvalid ? 0.85 : 0.45}
              />
            </mesh>
            {showLabels && (
              <Html position={[0, 3.0, 0]} center>
                <button
                  type="button"
                  onClick={(ev) => {
                    ev.stopPropagation();
                    onSelectFielder(f.id);
                  }}
                  className={`rounded px-1.5 py-0.5 text-[10px] font-semibold border shadow-sm whitespace-nowrap transition ${
                    isInvalid
                      ? "bg-rose-950/95 text-rose-200 border-rose-400"
                      : isSelected
                      ? "bg-purple-950/95 text-purple-100 border-purple-400"
                      : "bg-slate-950/90 text-cyan-100 border-cyan-500/40 hover:border-cyan-300"
                  }`}
                >
                  {f.position}
                </button>
              </Html>
            )}
          </group>
        );
      })}
    </>
  );
}

function Tactical2DCanvas({
  stadium,
  fielders,
  compareFielders,
  selectedFielderId,
  onSelectFielder,
  onMoveFielder,
  bowlingEnd,
  batterHand,
  windSpeedKmh,
  windDirectionDeg,
  estimatedZones,
  showHeatmap,
  showWind,
  showLabels,
}: Omit<Stadium3DViewportProps, "primaryDelivery" | "isLegal"> & {
  showHeatmap: boolean;
  showWind: boolean;
  showLabels: boolean;
}) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [dragId, setDragId] = useState<string | null>(null);
  const { rx, rz } = getBoundaryRadii(stadium);

  const clientToWorld = useCallback(
    (clientX: number, clientY: number): [number, number] => {
      const svg = svgRef.current;
      if (!svg) return [0, 0];
      const rect = svg.getBoundingClientRect();
      const nx = ((clientX - rect.left) / rect.width) * 200 - 100;
      const nz = ((clientY - rect.top) / rect.height) * 200 - 100;
      return [
        Math.round(Math.max(-rx - 2, Math.min(rx + 2, nx)) * 10) / 10,
        Math.round(Math.max(-rz - 2, Math.min(rz + 2, nz)) * 10) / 10,
      ];
    },
    [rx, rz]
  );

  const windAngleRad = useMemo(() => {
    if (windDirectionDeg === null) return 0;
    const rel = ((windDirectionDeg - (stadium?.pitch_orientation_deg || 0) + 540) % 360);
    return (rel * Math.PI) / 180;
  }, [windDirectionDeg, stadium?.pitch_orientation_deg]);

  return (
    <svg
      ref={svgRef}
      viewBox="-100 -100 200 200"
      className="h-full w-full select-none touch-none bg-[#060d1b]"
      onPointerMove={(e) => {
        if (!dragId) return;
        const [wx, wz] = clientToWorld(e.clientX, e.clientY);
        onMoveFielder(dragId, wx, wz, false);
      }}
      onPointerUp={(e) => {
        if (!dragId) return;
        const [wx, wz] = clientToWorld(e.clientX, e.clientY);
        onMoveFielder(dragId, wx, wz, true);
        setDragId(null);
      }}
      onPointerLeave={() => setDragId(null)}
    >
      {/* Outfield */}
      <ellipse cx="0" cy="0" rx={rx + 4} ry={rz + 4} fill="#0a2e1f" />
      <ellipse cx="0" cy="0" rx={rx} ry={rz} fill="#10492e" stroke="#38bdf8" strokeWidth="1.2" />
      <ellipse cx="0" cy="0" rx={rx * 0.65} ry={rz * 0.65} fill="#145838" opacity="0.7" />

      {/* 30-yard Inner Oval */}
      <rect
        x={-27.432}
        y={-37.492}
        width={54.864}
        height={74.984}
        rx={27.432}
        ry={27.432}
        fill="none"
        stroke="#e2e8f0"
        strokeWidth="0.9"
        strokeDasharray="2.5 2"
      />

      {/* Heatmap Wedges */}
      {showHeatmap &&
        estimatedZones.slice(0, 6).map((z) => {
          let ang = z.angle_center_deg;
          if (batterHand === "LHB") ang = (360 - ang) % 360;
          if (bowlingEnd === "south") ang = (ang + 180) % 360;
          const r1 = (ang - 20) * (Math.PI / 180);
          const r2 = (ang + 20) * (Math.PI / 180);
          const outer = Math.min(rx, rz) * 0.92;
          const d = `M 0 0 L ${Math.sin(r1) * outer} ${Math.cos(r1) * outer} A ${outer} ${outer} 0 0 1 ${Math.sin(r2) * outer} ${Math.cos(r2) * outer} Z`;
          return (
            <path
              key={z.zone}
              d={d}
              fill={z.is_boundary_zone ? "#a855f7" : "#06b6d4"}
              opacity={Math.min(0.32, Math.max(0.12, z.tendency_score / 250))}
            />
          );
        })}

      {/* 22-yard Pitch */}
      <rect x="-1.8" y="-11.3" width="3.6" height="22.6" fill="#c29b6c" rx="0.5" />
      <line x1="-2.2" y1="-8.84" x2="2.2" y2="-8.84" stroke="#fff" strokeWidth="0.5" />
      <line x1="-2.2" y1="8.84" x2="2.2" y2="8.84" stroke="#fff" strokeWidth="0.5" />

      {/* Striker / WK / Bowler */}
      <circle
        cx={batterHand === "RHB" ? -0.6 : 0.6}
        cy={bowlingEnd === "north" ? 8.84 : -8.84}
        r="1.6"
        fill="#f8fafc"
      />
      <circle cx="0" cy={bowlingEnd === "north" ? 13.4 : -13.4} r="1.5" fill="#fbbf24" />
      <circle cx="0" cy={bowlingEnd === "north" ? -11.5 : 11.5} r="1.6" fill="#22d3ee" />

      {/* Wind Vector Overlay */}
      {showWind && windSpeedKmh !== null && windDirectionDeg !== null && (
        <g transform={`translate(-75, -72) rotate(${(windAngleRad * 180) / Math.PI})`}>
          <line x1="0" y1="10" x2="0" y2="-10" stroke="#22d3ee" strokeWidth="1.8" />
          <polygon points="0,-13 -3.5,-6 3.5,-6" fill="#22d3ee" />
        </g>
      )}

      {/* Compare Ghost Fielders */}
      {compareFielders?.map((cf) => (
        <circle
          key={`cmp2d-${cf.id}`}
          cx={cf.x}
          cy={cf.z}
          r="2.4"
          fill="none"
          stroke="#c084fc"
          strokeWidth="0.9"
          strokeDasharray="1.4 1"
        />
      ))}

      {/* 9 Draggable Fielders */}
      {fielders.map((f) => {
        const isSel = f.id === selectedFielderId;
        const fill = !f.is_valid ? "#fb7185" : isSel ? "#c084fc" : "#06b6d4";
        return (
          <g
            key={f.id}
            transform={`translate(${f.x}, ${f.z})`}
            className="cursor-grab active:cursor-grabbing"
            onPointerDown={(e) => {
              e.stopPropagation();
              onSelectFielder(f.id);
              setDragId(f.id);
            }}
          >
            <circle r={isSel || !f.is_valid ? 3.8 : 2.9} fill={fill} opacity={0.25} />
            <circle r="2.1" fill={fill} stroke="#020617" strokeWidth="0.6" />
            {showLabels && (
              <text
                y="-3.8"
                textAnchor="middle"
                fontSize="3.4"
                fontWeight="600"
                fill={!f.is_valid ? "#fda4af" : isSel ? "#e9d5ff" : "#cffafe"}
              >
                {f.position}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

export default function Stadium3DViewport(props: Stadium3DViewportProps) {
  const [viewMode, setViewMode] = useState<"3d" | "2d">("3d");
  const [preset, setPreset] = useState<CameraPreset>("broadcast");
  const [presetTrigger, setPresetTrigger] = useState(0);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [showZones, setShowZones] = useState(true);
  const [showWind, setShowWind] = useState(true);
  const [showLabels, setShowLabels] = useState(true);
  const containerRef = useRef<HTMLDivElement | null>(null);

  const handlePreset = (next: CameraPreset) => {
    setPreset(next);
    setPresetTrigger((n) => n + 1);
  };

  const handleExportPng = () => {
    const canvas = containerRef.current?.querySelector("canvas");
    if (canvas) {
      const link = document.createElement("a");
      link.download = `${props.stadium?.code || "superscout"}-field-placement.png`;
      link.href = canvas.toDataURL("image/png");
      link.click();
      return;
    }
    const svg = containerRef.current?.querySelector("svg");
    if (svg) {
      const serialized = new XMLSerializer().serializeToString(svg);
      const blob = new Blob([serialized], { type: "image/svg+xml;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.download = `${props.stadium?.code || "superscout"}-field-placement.svg`;
      link.href = url;
      link.click();
      URL.revokeObjectURL(url);
    }
  };

  return (
    <div
      ref={containerRef}
      className="relative flex flex-col h-[430px] sm:h-[520px] lg:h-[600px] w-full overflow-hidden rounded-xl border border-cyan-500/25 bg-[#050a14] shadow-2xl shadow-cyan-950/30"
    >
      {/* Top Viewport Control Strip */}
      <div className="z-20 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/90 bg-[#070d1c]/90 px-3 py-2 backdrop-blur-md">
        <div className="flex items-center gap-1.5 flex-wrap">
          <div className="inline-flex rounded-lg border border-slate-700/80 bg-slate-900/90 p-0.5">
            <button
              type="button"
              onClick={() => setViewMode("3d")}
              className={`px-2.5 py-1 text-xs font-semibold rounded-md transition ${
                viewMode === "3d"
                  ? "bg-cyan-500 text-slate-950 shadow-sm shadow-cyan-400/50"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              3D Interactive
            </button>
            <button
              type="button"
              onClick={() => setViewMode("2d")}
              className={`px-2.5 py-1 text-xs font-semibold rounded-md transition ${
                viewMode === "2d"
                  ? "bg-cyan-500 text-slate-950 shadow-sm shadow-cyan-400/50"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              2D Tactical
            </button>
          </div>

          {viewMode === "3d" && (
            <div className="hidden sm:flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900/70 px-1.5 py-0.5">
              <Camera className="h-3.5 w-3.5 text-cyan-400 mr-1" />
              {(
                [
                  ["broadcast", "Broadcast"],
                  ["top", "Top-Down"],
                  ["bowler", "Bowler POV"],
                  ["angled", "Angled"],
                ] as [CameraPreset, string][]
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => handlePreset(id)}
                  className={`px-2 py-0.5 rounded text-[11px] font-medium transition ${
                    preset === id
                      ? "bg-blue-600/80 text-white"
                      : "text-slate-400 hover:text-slate-100"
                  }`}
                >
                  {label}
                </button>
              ))}
              <button
                type="button"
                onClick={() => handlePreset("broadcast")}
                title="Reset Camera"
                className="p-1 text-slate-400 hover:text-cyan-300"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
        </div>

        <div className="flex items-center gap-1.5 flex-wrap">
          <button
            type="button"
            onClick={() => setShowHeatmap((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium transition ${
              showHeatmap
                ? "border-purple-500/50 bg-purple-950/50 text-purple-200"
                : "border-slate-700 bg-slate-900 text-slate-400"
            }`}
          >
            <Flame className="h-3 w-3" /> Heatmap
          </button>
          <button
            type="button"
            onClick={() => setShowWind((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium transition ${
              showWind
                ? "border-cyan-500/50 bg-cyan-950/50 text-cyan-200"
                : "border-slate-700 bg-slate-900 text-slate-400"
            }`}
          >
            <Wind className="h-3 w-3" /> Wind
          </button>
          <button
            type="button"
            onClick={() => setShowZones((v) => !v)}
            className={`hidden md:inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium transition ${
              showZones
                ? "border-blue-500/50 bg-blue-950/50 text-blue-200"
                : "border-slate-700 bg-slate-900 text-slate-400"
            }`}
          >
            <Compass className="h-3 w-3" /> Distances
          </button>
          <button
            type="button"
            onClick={() => setShowLabels((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium transition ${
              showLabels
                ? "border-slate-600 bg-slate-800 text-slate-100"
                : "border-slate-800 bg-slate-900 text-slate-500"
            }`}
          >
            <Eye className="h-3 w-3" /> Labels
          </button>
          <button
            type="button"
            onClick={handleExportPng}
            title="Export Diagram"
            className="inline-flex items-center gap-1 rounded-md border border-cyan-500/40 bg-cyan-950/40 px-2 py-1 text-[11px] font-medium text-cyan-200 hover:bg-cyan-900/60"
          >
            <Download className="h-3 w-3" /> Export
          </button>
        </div>
      </div>

      {/* Main Canvas Area */}
      <div className="relative flex-1 min-h-0">
        {viewMode === "3d" ? (
          <WebGLErrorBoundary
            fallback={
              <div className="flex h-full flex-col">
                <div className="bg-amber-950/60 px-3 py-1 text-xs text-amber-200 border-b border-amber-500/30">
                  WebGL unavailable on this device — automatically switched to Interactive 2D Tactical View.
                </div>
                <div className="flex-1 min-h-0">
                  <Tactical2DCanvas
                    {...props}
                    showHeatmap={showHeatmap}
                    showWind={showWind}
                    showLabels={showLabels}
                  />
                </div>
              </div>
            }
          >
            <Canvas
              camera={{ position: [0, 72, 94], fov: 44, near: 0.5, far: 450 }}
              gl={{ preserveDrawingBuffer: true, antialias: true }}
              dpr={[1, 1.75]}
            >
              <CricketScene
                {...props}
                showHeatmap={showHeatmap}
                showZones={showZones}
                showWind={showWind}
                showLabels={showLabels}
                preset={preset}
                presetTrigger={presetTrigger}
              />
            </Canvas>
          </WebGLErrorBoundary>
        ) : (
          <Tactical2DCanvas
            {...props}
            showHeatmap={showHeatmap}
            showWind={showWind}
            showLabels={showLabels}
          />
        )}

        {/* Bottom HUD Legend Overlay */}
        <div className="pointer-events-none absolute bottom-2.5 left-3 right-3 flex flex-wrap items-center justify-between gap-2 text-[11px]">
          <div className="pointer-events-auto inline-flex items-center gap-3 rounded-lg border border-slate-800 bg-slate-950/85 px-2.5 py-1 text-slate-300 backdrop-blur">
            <span className="inline-flex items-center gap-1">
              <Move className="h-3 w-3 text-cyan-400" /> Drag any fielder pin to reposition
            </span>
            <span className="hidden sm:inline text-slate-500">|</span>
            <span className="hidden sm:inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-cyan-400" /> Legal
            </span>
            <span className="hidden sm:inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-purple-400" /> Selected
            </span>
            <span className="hidden sm:inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-rose-400" /> Violation
            </span>
          </div>

          <div
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-semibold backdrop-blur ${
              props.isLegal
                ? "border-emerald-500/40 bg-emerald-950/80 text-emerald-300"
                : "border-rose-500/50 bg-rose-950/85 text-rose-200 animate-pulse"
            }`}
          >
            <Layers className="h-3 w-3" />
            {props.isLegal ? "9 Fielders • Legal Setup" : "Fielding Violation Detected"}
          </div>
        </div>
      </div>
    </div>
  );
}
