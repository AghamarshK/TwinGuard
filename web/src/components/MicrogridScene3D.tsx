import { useEffect, useMemo, useRef } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Grid, Html, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";
import type {
  BusExport,
  DeviceExport,
  FrameSnapshot,
  LineExport,
  NetworkExport,
} from "../types/contracts";
import type { ViewMode } from "../store/useDemoStore";

export type CameraPreset = "overview" | "fault" | "island";

export interface LayerToggles {
  loads: boolean;
  ders: boolean;
  labels: boolean;
  particles: boolean;
  islands: boolean;
}

interface SceneProps {
  network: NetworkExport;
  frame: FrameSnapshot | undefined;
  viewMode: ViewMode;
  selectedElementId: string | null;
  onSelectElement: (id: string) => void;
  cameraPreset: CameraPreset;
  presetTrigger: number;
  layers: LayerToggles;
}

function voltageColor(v: number | undefined, energized: boolean): string {
  if (!energized || v === undefined) return "#475569";
  if (v < 0.95 || v > 1.05) return "#fb7185";
  if (v < 0.965 || v > 1.035) return "#fbbf24";
  return "#34d399";
}

function priorityColor(priority: DeviceExport["priority"], unsupplied: boolean): string {
  if (unsupplied) return "#1e293b";
  if (priority === "critical") return "#f43f5e";
  if (priority === "important") return "#f59e0b";
  return "#38bdf8";
}

function CameraController({
  preset,
  trigger,
  faultPos,
  gfmPos,
}: {
  preset: CameraPreset;
  trigger: number;
  faultPos: THREE.Vector3 | null;
  gfmPos: THREE.Vector3 | null;
}) {
  const { camera } = useThree();
  const controlsRef = useRef<OrbitControlsImpl | null>(null);
  const targetPos = useRef(new THREE.Vector3(0, 20, 29));
  const targetLook = useRef(new THREE.Vector3(0, 0, 2.5));
  const animating = useRef(false);

  useEffect(() => {
    if (preset === "overview") {
      targetPos.current.set(0, 20, 29);
      targetLook.current.set(0, 0, 2.5);
    } else if (preset === "fault" && faultPos) {
      targetPos.current.set(faultPos.x + 5.5, 8.5, faultPos.z + 10.5);
      targetLook.current.copy(faultPos);
    } else if (preset === "island" && gfmPos) {
      targetPos.current.set(gfmPos.x + 5, 10, gfmPos.z + 11.5);
      targetLook.current.copy(gfmPos);
    }
    animating.current = true;
  }, [preset, trigger, faultPos, gfmPos]);

  useFrame((_, delta) => {
    if (!animating.current) return;
    const step = Math.min(1, delta * 3.8);
    camera.position.lerp(targetPos.current, step);
    if (controlsRef.current) {
      controlsRef.current.target.lerp(targetLook.current, step);
      controlsRef.current.update();
    }
    if (camera.position.distanceTo(targetPos.current) < 0.08) {
      animating.current = false;
    }
  });

  return (
    <OrbitControls
      ref={controlsRef}
      makeDefault
      enableDamping
      dampingFactor={0.08}
      maxPolarAngle={Math.PI / 2 - 0.04}
      minDistance={5}
      maxDistance={85}
      onStart={() => {
        animating.current = false;
      }}
    />
  );
}

function SubstationTower({ position }: { position: THREE.Vector3 }) {
  const pulseRef = useRef<THREE.Mesh>(null);
  useFrame((state) => {
    if (!pulseRef.current) return;
    const s = 1 + 0.14 * Math.sin(state.clock.elapsedTime * 2.8);
    pulseRef.current.scale.set(s, 1, s);
  });
  return (
    <group position={[position.x, 0, position.z - 1.55]}>
      {/* Base pad */}
      <mesh position={[0, 0.12, 0]}>
        <boxGeometry args={[2.1, 0.24, 1.5]} />
        <meshStandardMaterial color="#1e293b" metalness={0.5} roughness={0.4} />
      </mesh>
      {/* Twin transformer blocks */}
      <mesh position={[-0.5, 0.78, 0]}>
        <boxGeometry args={[0.7, 1.1, 0.8]} />
        <meshStandardMaterial color="#334155" metalness={0.6} roughness={0.35} />
      </mesh>
      <mesh position={[0.5, 0.78, 0]}>
        <boxGeometry args={[0.7, 1.1, 0.8]} />
        <meshStandardMaterial color="#334155" metalness={0.6} roughness={0.35} />
      </mesh>
      {/* Overhead mast */}
      <mesh position={[0, 2.0, 0]}>
        <cylinderGeometry args={[0.08, 0.14, 2.2, 10]} />
        <meshStandardMaterial color="#64748b" metalness={0.7} roughness={0.25} />
      </mesh>
      {/* Live beacon */}
      <mesh ref={pulseRef} position={[0, 3.15, 0]}>
        <sphereGeometry args={[0.24, 16, 16]} />
        <meshStandardMaterial color="#38bdf8" emissive="#0ea5e9" emissiveIntensity={1.2} />
      </mesh>
      <Html position={[0, 3.85, 0]} center distanceFactor={28}>
        <div className="pointer-events-none select-none whitespace-nowrap rounded-full border border-sky-400/50 bg-slate-950/85 px-2 py-0.5 text-[10px] font-semibold text-sky-300 shadow">
          Main Grid
        </div>
      </Html>
    </group>
  );
}

function LineMesh({
  line,
  fromBus,
  toBus,
  closed,
  loadingPct,
  isFault,
  showParticles,
  onSelect,
}: {
  line: LineExport;
  fromBus: BusExport;
  toBus: BusExport;
  closed: boolean;
  loadingPct: number;
  isFault: boolean;
  showParticles: boolean;
  onSelect: (id: string) => void;
}) {
  const p1Ref = useRef<THREE.Mesh>(null);
  const p2Ref = useRef<THREE.Mesh>(null);
  const p3Ref = useRef<THREE.Mesh>(null);
  const armRef = useRef<THREE.Mesh>(null);

  const { start, end, mid, length, quat } = useMemo(() => {
    const s = new THREE.Vector3(fromBus.position.x, 0.28, fromBus.position.z);
    const e = new THREE.Vector3(toBus.position.x, 0.28, toBus.position.z);
    const dir = new THREE.Vector3().subVectors(e, s);
    const len = dir.length();
    const m = new THREE.Vector3().addVectors(s, e).multiplyScalar(0.5);
    const q = new THREE.Quaternion().setFromUnitVectors(
      new THREE.Vector3(0, 1, 0),
      dir.clone().normalize(),
    );
    return { start: s, end: e, mid: m, length: len, quat: q };
  }, [fromBus, toBus]);

  useFrame((state, delta) => {
    // Smoothly pivot the switch gate arm between closed (0) and open (0.9 rad).
    if (armRef.current) {
      const targetRot = closed ? 0 : 0.95;
      armRef.current.rotation.y = THREE.MathUtils.lerp(
        armRef.current.rotation.y,
        targetRot,
        Math.min(1, delta * 8),
      );
    }
    if (!showParticles || !closed) return;
    const speed = 0.28 + Math.min(1.4, loadingPct / 85);
    const baseT = state.clock.elapsedTime * speed;
    if (p1Ref.current) p1Ref.current.position.lerpVectors(start, end, baseT % 1);
    if (p2Ref.current) p2Ref.current.position.lerpVectors(start, end, (baseT + 0.33) % 1);
    if (p3Ref.current) p3Ref.current.position.lerpVectors(start, end, (baseT + 0.66) % 1);
  });

  const color = isFault
    ? "#fb7185"
    : !closed
      ? "#334155"
      : loadingPct > 100
        ? "#fb7185"
        : loadingPct > 80
          ? "#fbbf24"
          : line.is_tie
            ? "#818cf8"
            : "#38bdf8";

  const radius = isFault ? 0.16 : closed ? 0.08 + Math.min(0.08, loadingPct / 950) : 0.04;

  return (
    <group>
      {/* Power cable */}
      <mesh position={mid} quaternion={quat} onClick={() => onSelect(line.switch_id ?? line.line_id)}>
        <cylinderGeometry args={[radius, radius, length, 10]} />
        <meshStandardMaterial
          color={color}
          emissive={isFault ? "#e11d48" : closed ? color : "#000000"}
          emissiveIntensity={isFault ? 0.95 : closed ? 0.35 : 0}
          transparent={!closed}
          opacity={closed ? 0.95 : 0.28}
        />
      </mesh>

      {/* Switch gate with animated arm */}
      {line.switch_id && (
        <group position={[mid.x, 0.36, mid.z]} onClick={() => onSelect(line.switch_id!)}>
          <mesh>
            <boxGeometry args={[0.38, 0.12, 0.38]} />
            <meshStandardMaterial color="#0f172a" metalness={0.5} roughness={0.4} />
          </mesh>
          <mesh ref={armRef} position={[0, 0.16, 0]}>
            <boxGeometry args={[0.42, 0.14, 0.14]} />
            <meshStandardMaterial
              color={isFault ? "#fb7185" : closed ? "#10b981" : "#f59e0b"}
              emissive={isFault ? "#fb7185" : closed ? "#059669" : "#d97706"}
              emissiveIntensity={isFault ? 1.1 : 0.45}
            />
          </mesh>
        </group>
      )}

      {/* 3-particle animated flow stream */}
      {showParticles && closed && (
        <>
          <mesh ref={p1Ref}>
            <sphereGeometry args={[0.12, 8, 8]} />
            <meshBasicMaterial color="#e0f2fe" />
          </mesh>
          <mesh ref={p2Ref}>
            <sphereGeometry args={[0.095, 8, 8]} />
            <meshBasicMaterial color="#7dd3fc" />
          </mesh>
          <mesh ref={p3Ref}>
            <sphereGeometry args={[0.08, 8, 8]} />
            <meshBasicMaterial color="#38bdf8" />
          </mesh>
        </>
      )}
    </group>
  );
}

function FaultBeacon({ position, faultId }: { position: THREE.Vector3; faultId: string }) {
  const ring1Ref = useRef<THREE.Mesh>(null);
  const ring2Ref = useRef<THREE.Mesh>(null);
  const gemRef = useRef<THREE.Mesh>(null);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    if (gemRef.current) {
      gemRef.current.rotation.y = t * 2.2;
      gemRef.current.position.y = 1.6 + 0.18 * Math.sin(t * 4);
    }
    if (ring1Ref.current) {
      const s = 1 + 0.9 * ((t * 0.9) % 1);
      ring1Ref.current.scale.set(s, s, 1);
      (ring1Ref.current.material as THREE.MeshBasicMaterial).opacity =
        0.75 * (1 - ((t * 0.9) % 1));
    }
    if (ring2Ref.current) {
      const p = (t * 0.9 + 0.5) % 1;
      const s = 1 + 0.9 * p;
      ring2Ref.current.scale.set(s, s, 1);
      (ring2Ref.current.material as THREE.MeshBasicMaterial).opacity = 0.75 * (1 - p);
    }
  });

  return (
    <group position={[position.x, 0.12, position.z]}>
      <mesh ref={gemRef} position={[0, 1.6, 0]}>
        <octahedronGeometry args={[0.5, 0]} />
        <meshStandardMaterial color="#fb7185" emissive="#e11d48" emissiveIntensity={1.5} />
      </mesh>
      <mesh ref={ring1Ref} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.06, 0]}>
        <ringGeometry args={[0.6, 0.85, 28]} />
        <meshBasicMaterial color="#fb7185" transparent opacity={0.75} side={THREE.DoubleSide} />
      </mesh>
      <mesh ref={ring2Ref} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.05, 0]}>
        <ringGeometry args={[0.6, 0.85, 28]} />
        <meshBasicMaterial color="#f43f5e" transparent opacity={0.5} side={THREE.DoubleSide} />
      </mesh>
      <Html position={[0, 2.55, 0]} center distanceFactor={28}>
        <div className="pointer-events-none select-none whitespace-nowrap rounded-full border border-rose-400 bg-rose-950/90 px-2 py-0.5 text-[10px] font-bold text-rose-200 shadow-lg shadow-rose-950/70">
          FAULT · {faultId}
        </div>
      </Html>
    </group>
  );
}

function BatteryModel({
  position,
  soc,
  powerMw,
  onSelect,
}: {
  position: THREE.Vector3;
  soc: number;
  powerMw: number;
  onSelect: () => void;
}) {
  const haloRef = useRef<THREE.Mesh>(null);
  const fillHeight = Math.max(0.2, soc * 2.25);

  useFrame((state) => {
    if (haloRef.current) {
      haloRef.current.rotation.z = state.clock.elapsedTime * 1.4;
    }
  });

  const socColor = soc < 0.2 ? "#fb7185" : soc > 0.85 ? "#fbbf24" : "#10b981";
  return (
    <group position={[position.x, 0, position.z - 1.75]} onClick={onSelect}>
      {/* Base pedestal */}
      <mesh position={[0, 0.1, 0]}>
        <cylinderGeometry args={[0.78, 0.84, 0.2, 24]} />
        <meshStandardMaterial color="#1e293b" metalness={0.5} roughness={0.4} />
      </mesh>
      {/* Glass tank */}
      <mesh position={[0, 1.35, 0]}>
        <cylinderGeometry args={[0.62, 0.62, 2.5, 24]} />
        <meshStandardMaterial
          color="#334155"
          transparent
          opacity={0.28}
          roughness={0.15}
          metalness={0.4}
        />
      </mesh>
      {/* Glowing SoC liquid fill */}
      <mesh position={[0, 0.18 + fillHeight / 2, 0]}>
        <cylinderGeometry args={[0.5, 0.5, fillHeight, 24]} />
        <meshStandardMaterial
          color={socColor}
          emissive={socColor}
          emissiveIntensity={0.8}
        />
      </mesh>
      {/* Rotating energy ring */}
      <mesh ref={haloRef} position={[0, 2.75, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.45, 0.72, 24, 1, 0, Math.PI * 1.4]} />
        <meshBasicMaterial
          color={powerMw >= 0 ? "#22d3ee" : "#fbbf24"}
          side={THREE.DoubleSide}
        />
      </mesh>
      <Html position={[0, 3.35, 0]} center distanceFactor={28}>
        <div className="pointer-events-none select-none whitespace-nowrap rounded-full border border-emerald-400/50 bg-slate-950/85 px-2 py-0.5 text-[10px] font-semibold text-emerald-300 shadow">
          BESS · {(soc * 100).toFixed(0)}%
        </div>
      </Html>
    </group>
  );
}

function PvPanelModel({
  deviceId,
  position,
  onSelect,
}: {
  deviceId: string;
  position: THREE.Vector3;
  onSelect: () => void;
}) {
  return (
    <group position={[position.x, 0.1, position.z + 1.5]} onClick={onSelect}>
      <mesh position={[0, 0.42, 0]}>
        <cylinderGeometry args={[0.09, 0.12, 0.84, 8]} />
        <meshStandardMaterial color="#64748b" metalness={0.6} roughness={0.3} />
      </mesh>
      <mesh position={[0, 0.92, 0]} rotation={[-0.48, 0, 0]}>
        <boxGeometry args={[1.45, 0.08, 0.98]} />
        <meshStandardMaterial
          color="#0284c7"
          emissive="#0ea5e9"
          emissiveIntensity={0.55}
          metalness={0.5}
          roughness={0.25}
        />
      </mesh>
      <Html position={[0, 1.75, 0]} center distanceFactor={30}>
        <div className="pointer-events-none select-none whitespace-nowrap rounded border border-cyan-400/40 bg-slate-950/80 px-1.5 py-0.5 text-[9px] font-medium text-cyan-300">
          {deviceId.toUpperCase()}
        </div>
      </Html>
    </group>
  );
}

function IslandZones({
  islands,
  busMap,
}: {
  islands: string[][];
  busMap: Map<string, BusExport>;
}) {
  const palette = ["#22d3ee", "#a855f7", "#34d399"];
  return (
    <group>
      {islands.map((busIds, idx) => {
        const pts = busIds
          .map((id) => busMap.get(id))
          .filter((b): b is BusExport => Boolean(b));
        if (pts.length === 0) return null;
        const cx = pts.reduce((s, b) => s + b.position.x, 0) / pts.length;
        const cz = pts.reduce((s, b) => s + b.position.z, 0) / pts.length;
        const r = Math.max(
          2.6,
          ...pts.map((b) => Math.hypot(b.position.x - cx, b.position.z - cz) + 1.6),
        );
        return (
          <group key={idx} position={[cx, -0.02, cz]}>
            <mesh rotation={[-Math.PI / 2, 0, 0]}>
              <circleGeometry args={[r, 48]} />
              <meshBasicMaterial
                color={palette[idx % palette.length]}
                transparent
                opacity={0.075}
                depthWrite={false}
              />
            </mesh>
            <mesh rotation={[-Math.PI / 2, 0, 0]}>
              <ringGeometry args={[r - 0.14, r, 48]} />
              <meshBasicMaterial
                color={palette[idx % palette.length]}
                transparent
                opacity={0.35}
                side={THREE.DoubleSide}
                depthWrite={false}
              />
            </mesh>
          </group>
        );
      })}
    </group>
  );
}

export default function MicrogridScene3D({
  network,
  frame,
  viewMode,
  selectedElementId,
  onSelectElement,
  cameraPreset,
  presetTrigger,
  layers,
}: SceneProps) {
  const busMap = useMemo(
    () => new Map(network.buses.map((b) => [b.bus_id, b])),
    [network.buses],
  );

  const energizedSet = useMemo(() => {
    const s = new Set<string>();
    for (const island of frame?.true_islands ?? []) {
      for (const id of island) s.add(id);
    }
    return s;
  }, [frame]);

  const voltages =
    viewMode === "agent_belief" && frame && Object.keys(frame.belief_bus_voltages_pu).length > 0
      ? frame.belief_bus_voltages_pu
      : viewMode === "twin_preview" &&
          frame &&
          Object.keys(frame.twin_predicted_voltages_pu).length > 0
        ? frame.twin_predicted_voltages_pu
        : frame?.true_bus_voltages_pu ?? {};

  const switches =
    viewMode === "agent_belief" && frame && Object.keys(frame.belief_switch_states).length > 0
      ? frame.belief_switch_states
      : frame?.true_switch_states ?? {};

  const faultLine = network.lines.find((l) => l.switch_id === frame?.fault_location);
  const faultPos = useMemo(() => {
    if (!faultLine) return null;
    const u = busMap.get(faultLine.from_bus);
    const v = busMap.get(faultLine.to_bus);
    if (!u || !v) return null;
    return new THREE.Vector3(
      (u.position.x + v.position.x) / 2,
      0,
      (u.position.z + v.position.z) / 2,
    );
  }, [faultLine, busMap]);

  const mainBus = network.buses.find((b) => b.is_main_grid);
  const gfmBus = network.buses.find((b) => b.is_gfm_bus);
  const gfmPos = useMemo(
    () => (gfmBus ? new THREE.Vector3(gfmBus.position.x, 0, gfmBus.position.z) : null),
    [gfmBus],
  );

  return (
    <Canvas camera={{ position: [0, 20, 29], fov: 44 }} className="h-[500px] w-full rounded-lg">
      <color attach="background" args={["#040812"]} />
      <fog attach="fog" args={["#040812", 42, 92]} />
      <ambientLight intensity={0.7} />
      <directionalLight position={[18, 30, 18]} intensity={1.25} />
      <pointLight position={[-14, 14, -10]} intensity={0.6} color="#38bdf8" />
      <pointLight position={[12, 10, 12]} intensity={0.4} color="#22d3ee" />

      <Grid
        args={[90, 90]}
        position={[0, -0.06, 2]}
        cellSize={2}
        cellThickness={0.45}
        cellColor="#0f172a"
        sectionSize={10}
        sectionThickness={0.85}
        sectionColor="#1e293b"
        fadeDistance={75}
      />

      {layers.islands && frame && (
        <IslandZones islands={frame.true_islands} busMap={busMap} />
      )}

      {mainBus && (
        <SubstationTower
          position={new THREE.Vector3(mainBus.position.x, 0, mainBus.position.z)}
        />
      )}

      {network.lines.map((line) => {
        const u = busMap.get(line.from_bus);
        const v = busMap.get(line.to_bus);
        if (!u || !v) return null;
        const closed = line.switch_id ? (switches[line.switch_id] ?? !line.is_tie) : true;
        return (
          <LineMesh
            key={line.line_id}
            line={line}
            fromBus={u}
            toBus={v}
            closed={closed}
            loadingPct={frame?.true_line_loading_pct[line.line_id] ?? 0}
            isFault={frame?.fault_location === line.switch_id}
            showParticles={layers.particles}
            onSelect={onSelectElement}
          />
        );
      })}

      {network.buses.map((bus) => {
        const energized = energizedSet.size === 0 || energizedSet.has(bus.bus_id);
        const color = voltageColor(voltages[bus.bus_id], energized);
        const isSelected = selectedElementId === bus.bus_id;
        const isBad = frame?.suspected_bad_sensors.includes(bus.bus_id);
        const hasTwinGhost =
          viewMode === "twin_preview" && frame?.twin_predicted_voltages_pu[bus.bus_id] !== undefined;
        const r = bus.is_main_grid || bus.is_gfm_bus ? 0.65 : isSelected ? 0.52 : 0.42;
        return (
          <group key={bus.bus_id} position={[bus.position.x, 0.28, bus.position.z]}>
            <mesh onClick={() => onSelectElement(bus.bus_id)}>
              <sphereGeometry args={[r, 24, 24]} />
              <meshStandardMaterial
                color={color}
                emissive={color}
                emissiveIntensity={isSelected ? 1.1 : 0.45}
                transparent={viewMode === "twin_preview"}
                opacity={viewMode === "twin_preview" ? 0.6 : 1}
              />
            </mesh>
            {/* Selection / bad-sensor halo */}
            {(isBad || isSelected) && (
              <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.22, 0]}>
                <ringGeometry args={[r + 0.18, r + 0.35, 28]} />
                <meshBasicMaterial
                  color={isBad ? "#fbbf24" : "#f8fafc"}
                  side={THREE.DoubleSide}
                />
              </mesh>
            )}
            {/* Twin Preview ghost wireframe shell */}
            {hasTwinGhost && (
              <mesh>
                <sphereGeometry args={[r + 0.28, 16, 16]} />
                <meshBasicMaterial
                  color={frame?.twin_passed === false ? "#fb7185" : "#22d3ee"}
                  wireframe
                  transparent
                  opacity={0.55}
                />
              </mesh>
            )}
            {layers.labels && (
              <Html position={[0, r + 0.48, 0]} center distanceFactor={28}>
                <div className="pointer-events-none select-none whitespace-nowrap rounded bg-slate-950/80 px-1 py-0.5 text-[9px] text-slate-200">
                  {bus.index}
                </div>
              </Html>
            )}
          </group>
        );
      })}

      {network.devices.map((dev) => {
        const bus = busMap.get(dev.bus_id);
        if (!bus) return null;
        const pos = new THREE.Vector3(bus.position.x, 0, bus.position.z);
        if (dev.kind === "battery" && layers.ders) {
          return (
            <BatteryModel
              key={dev.device_id}
              position={pos}
              soc={frame?.true_battery_soc ?? 0.65}
              powerMw={frame?.true_battery_power_mw ?? 0}
              onSelect={() => onSelectElement(dev.device_id)}
            />
          );
        }
        if (dev.kind === "pv" && layers.ders) {
          return (
            <PvPanelModel
              key={dev.device_id}
              deviceId={dev.device_id}
              position={pos}
              onSelect={() => onSelectElement(dev.device_id)}
            />
          );
        }
        if (dev.kind === "load" && layers.loads) {
          const unsup = frame?.true_unsupplied_loads.includes(dev.device_id) ?? false;
          const height = 0.48 + Math.min(2.1, dev.rated_mw * 5.2);
          const col = priorityColor(dev.priority, unsup);
          return (
            <group
              key={dev.device_id}
              position={[bus.position.x, 0, bus.position.z + 0.88]}
              onClick={() => onSelectElement(dev.device_id)}
            >
              <mesh position={[0, height / 2, 0]}>
                <boxGeometry args={[0.42, height, 0.42]} />
                <meshStandardMaterial
                  color={col}
                  emissive={unsup ? "#000000" : col}
                  emissiveIntensity={0.22}
                  transparent={unsup}
                  opacity={unsup ? 0.32 : 0.94}
                />
              </mesh>
              {/* Rooftop status LED cap */}
              <mesh position={[0, height + 0.05, 0]}>
                <boxGeometry args={[0.34, 0.06, 0.34]} />
                <meshStandardMaterial
                  color={unsup ? "#334155" : col}
                  emissive={unsup ? "#000000" : col}
                  emissiveIntensity={unsup ? 0 : 0.9}
                />
              </mesh>
            </group>
          );
        }
        return null;
      })}

      {faultPos && <FaultBeacon position={faultPos} faultId={frame?.fault_location ?? ""} />}

      <CameraController
        preset={cameraPreset}
        trigger={presetTrigger}
        faultPos={faultPos}
        gfmPos={gfmPos}
      />
    </Canvas>
  );
}
