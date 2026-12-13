import { Suspense, lazy, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Camera, Pause, Play, RotateCcw } from "lucide-react";
import { fetchEpisodeBundle, fetchNetwork } from "../lib/api";
import { useDemoStore, type ViewMode } from "../store/useDemoStore";
import type { CameraPreset, LayerToggles } from "../components/MicrogridScene3D";

const MicrogridScene3D = lazy(() => import("../components/MicrogridScene3D"));

export function LiveGridTab() {
  const {
    selectedEpisodeId,
    frameIndex,
    isPlaying,
    speed,
    viewMode,
    selectedElementId,
    setFrameIndex,
    stepFrame,
    setIsPlaying,
    setSpeed,
    setViewMode,
    setSelectedElementId,
  } = useDemoStore();

  const [cameraPreset, setCameraPreset] = useState<CameraPreset>("overview");
  const [presetTrigger, setPresetTrigger] = useState(0);
  const [layers, setLayers] = useState<LayerToggles>({
    loads: true,
    ders: true,
    labels: false,
    particles: true,
    islands: true,
  });

  const netQuery = useQuery({ queryKey: ["network"], queryFn: fetchNetwork });
  const epQuery = useQuery({
    queryKey: ["episode", selectedEpisodeId],
    queryFn: () => fetchEpisodeBundle(selectedEpisodeId!),
    enabled: Boolean(selectedEpisodeId),
  });

  const frames = epQuery.data?.frames.frames ?? [];
  const maxFrame = Math.max(0, frames.length - 1);
  const frame = frames[Math.min(frameIndex, maxFrame)];

  useEffect(() => {
    if (!isPlaying || frames.length <= 1) return;
    const id = window.setInterval(() => stepFrame(maxFrame), Math.max(150, 900 / speed));
    return () => window.clearInterval(id);
  }, [isPlaying, speed, maxFrame, frames.length, stepFrame]);

  if (!netQuery.data) {
    return <div className="p-6 text-slate-400">Loading network topology…</div>;
  }

  const triggerCamera = (preset: CameraPreset) => {
    setCameraPreset(preset);
    setPresetTrigger((n) => n + 1);
  };

  return (
    <div className="space-y-4">
      {/* Controls bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#0f172a] p-3">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setIsPlaying(!isPlaying)}
            className="flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
          >
            {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            {isPlaying ? "Pause" : "Play"}
          </button>
          <button
            onClick={() => {
              setIsPlaying(false);
              setFrameIndex(0);
            }}
            className="rounded-lg border border-slate-700 bg-slate-800 p-1.5 text-slate-200 hover:border-cyan-500"
            title="Reset timeline"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
          <select
            value={speed}
            onChange={(e) => setSpeed(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-200"
          >
            <option value={0.5}>0.5x</option>
            <option value={1}>1x</option>
            <option value={2}>2x</option>
          </select>
        </div>

        {/* View modes */}
        <div className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 p-1">
          {(
            [
              ["ground_truth", "Ground Truth"],
              ["agent_belief", "Agent Belief"],
              ["twin_preview", "Twin Preview"],
            ] as [ViewMode, string][]
          ).map(([mode, label]) => (
            <button
              key={mode}
              onClick={() => setViewMode(mode)}
              className={`rounded px-2.5 py-1 text-xs font-medium transition ${
                viewMode === mode
                  ? "bg-cyan-500 text-slate-950"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Camera presets */}
        <div className="flex items-center gap-1.5">
          <Camera className="h-3.5 w-3.5 text-slate-400" />
          {(
            [
              ["overview", "Overview"],
              ["fault", "Fault Focus"],
              ["island", "Island Focus"],
            ] as [CameraPreset, string][]
          ).map(([preset, label]) => (
            <button
              key={preset}
              onClick={() => triggerCamera(preset)}
              className={`rounded border px-2 py-1 text-[11px] transition ${
                cameraPreset === preset
                  ? "border-cyan-400 bg-cyan-500/15 text-cyan-300"
                  : "border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Main 3D viewport + detail sidebar */}
      <div className="grid gap-4 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-[#070d1a] p-3 lg:col-span-3">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium text-slate-200">
                IEEE 33-Bus 3D Microgrid · {viewMode.replace("_", " ")}
              </span>
              <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-amber-300">
                simulation, quasi-static plant
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              {(
                [
                  ["loads", "Loads"],
                  ["ders", "PV/BESS"],
                  ["particles", "Flow"],
                  ["islands", "Islands"],
                  ["labels", "Labels"],
                ] as [keyof LayerToggles, string][]
              ).map(([key, label]) => (
                <label key={key} className="flex cursor-pointer items-center gap-1 text-[11px]">
                  <input
                    type="checkbox"
                    checked={layers[key]}
                    onChange={(e) => setLayers({ ...layers, [key]: e.target.checked })}
                    className="accent-cyan-400"
                  />
                  {label}
                </label>
              ))}
            </div>
          </div>

          <div className="relative overflow-hidden rounded-lg border border-slate-800/80">
            <Suspense
              fallback={
                <div className="flex h-[480px] items-center justify-center bg-[#050914] text-sm text-slate-400">
                  Loading 3D Three.js scene…
                </div>
              }
            >
              <MicrogridScene3D
                network={netQuery.data}
                frame={frame}
                viewMode={viewMode}
                selectedElementId={selectedElementId}
                onSelectElement={setSelectedElementId}
                cameraPreset={cameraPreset}
                presetTrigger={presetTrigger}
                layers={layers}
              />
            </Suspense>
            <div className="pointer-events-none absolute bottom-2 left-2 flex gap-3 rounded bg-slate-950/80 px-2.5 py-1 text-[10px] text-slate-300">
              <span>● Green: 0.95–1.05 pu</span>
              <span className="text-amber-300">● Amber: near limit</span>
              <span className="text-rose-400">● Red: violation / fault</span>
              <span className="text-cyan-300">◇ Drag to orbit · scroll to zoom</span>
            </div>
          </div>

          {/* Scrubbable timeline */}
          <div className="mt-3 flex items-center gap-3">
            <span className="w-16 font-mono text-[11px] text-slate-400">
              {Math.min(frameIndex, maxFrame) + 1}/{Math.max(1, frames.length)}
            </span>
            <input
              type="range"
              min={0}
              max={maxFrame}
              value={Math.min(frameIndex, maxFrame)}
              onChange={(e) => {
                setIsPlaying(false);
                setFrameIndex(Number(e.target.value));
              }}
              className="w-full accent-cyan-400"
            />
            <span className="w-16 text-right font-mono text-[11px] text-cyan-300">
              {frame ? `${frame.time_s.toFixed(1)}s` : "0.0s"}
            </span>
          </div>

          {frame && (
            <div className="mt-2 rounded-lg border border-slate-800 bg-slate-900/60 px-3 py-2 text-xs text-slate-300">
              <span className="font-semibold text-cyan-300">
                [{frame.node}] {frame.event_type}:
              </span>{" "}
              {frame.summary}
            </div>
          )}
        </div>

        {/* Right telemetry inspector */}
        <div className="space-y-4 rounded-xl border border-slate-800 bg-[#0f172a] p-4 text-xs">
          <div>
            <h3 className="font-semibold uppercase tracking-wider text-slate-400">
              Frame Telemetry
            </h3>
            <div className="mt-2 space-y-1.5 text-slate-200">
              <Row label="Fault" value={epQuery.data?.frames.fault_type ?? "—"} />
              <Row label="Location" value={frame?.fault_location ?? "—"} />
              <Row
                label="Battery SoC"
                value={frame ? `${(frame.true_battery_soc * 100).toFixed(1)}%` : "—"}
              />
              <Row
                label="Battery Power"
                value={frame ? `${frame.true_battery_power_mw.toFixed(3)} MW` : "—"}
              />
              <Row label="Islands" value={frame ? String(frame.true_islands.length) : "—"} />
              <Row
                label="Unsupplied"
                value={frame ? String(frame.true_unsupplied_loads.length) : "—"}
              />
              <Row
                label="True Violations"
                value={frame ? String(frame.true_violations.length) : "—"}
              />
              <Row
                label="Twin Verdict"
                value={
                  frame?.twin_passed === null || frame?.twin_passed === undefined
                    ? "—"
                    : frame.twin_passed
                      ? "PASS"
                      : "FAIL"
                }
              />
            </div>
          </div>

          {selectedElementId && (
            <div className="border-t border-slate-800 pt-3">
              <h3 className="font-semibold uppercase tracking-wider text-cyan-300">
                Selected: {selectedElementId}
              </h3>
              <div className="mt-2 space-y-1 text-slate-300">
                <Row
                  label="True V (pu)"
                  value={frame?.true_bus_voltages_pu[selectedElementId]?.toFixed(4) ?? "—"}
                />
                <Row
                  label="Belief V (pu)"
                  value={frame?.belief_bus_voltages_pu[selectedElementId]?.toFixed(4) ?? "—"}
                />
                <Row
                  label="Twin V (pu)"
                  value={frame?.twin_predicted_voltages_pu[selectedElementId]?.toFixed(4) ?? "—"}
                />
              </div>
            </div>
          )}

          {epQuery.data?.result && (
            <div className="border-t border-slate-800 pt-3 text-slate-400">
              <div>Seed: {epQuery.data.result.seed}</div>
              <div className="truncate">
                Hash: {epQuery.data.result.config_hash?.slice(0, 16)}…
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-slate-400">{label}</span>
      <span className="font-mono text-slate-100">{value}</span>
    </div>
  );
}
