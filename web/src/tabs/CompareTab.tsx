import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Pause, Play, RotateCcw } from "lucide-react";
import { fetchEpisodeBundle, fetchLibrary, fetchNetwork } from "../lib/api";
import { useDemoStore } from "../store/useDemoStore";
import type { FrameSnapshot, LibraryEntry, NetworkExport } from "../types/contracts";

function voltageColor(v: number | undefined): string {
  if (v === undefined) return "#64748b";
  if (v < 0.95 || v > 1.05) return "#fb7185";
  if (v < 0.965 || v > 1.035) return "#fbbf24";
  return "#34d399";
}

function MiniFeeder({
  network,
  frame,
  title,
  accent,
}: {
  network: NetworkExport;
  frame: FrameSnapshot | undefined;
  title: string;
  accent: string;
}) {
  const busMap = new Map(network.buses.map((b) => [b.bus_id, b]));
  const switches = frame?.true_switch_states ?? {};
  const voltages = frame?.true_bus_voltages_pu ?? {};

  return (
    <div className="rounded-lg border border-slate-800 bg-[#050914] p-3">
      <div className="mb-1.5 flex items-center justify-between text-xs">
        <span className={`font-semibold ${accent}`}>{title}</span>
        <span className="font-mono text-[11px] text-slate-400">
          {frame ? `[${frame.node}] t=${frame.time_s.toFixed(1)}s` : "—"}
        </span>
      </div>
      <svg viewBox="-22 -11 44 26" className="h-[220px] w-full rounded bg-[#03060f]">
        {network.lines.map((line) => {
          const u = busMap.get(line.from_bus);
          const v = busMap.get(line.to_bus);
          if (!u || !v) return null;
          const closed = line.switch_id ? (switches[line.switch_id] ?? !line.is_tie) : true;
          const isFault = frame?.fault_location === line.switch_id;
          return (
            <line
              key={line.line_id}
              x1={u.position.x}
              y1={u.position.z}
              x2={v.position.x}
              y2={v.position.z}
              stroke={isFault ? "#fb7185" : closed ? "#38bdf8" : "#334155"}
              strokeWidth={isFault ? 0.55 : closed ? 0.34 : 0.22}
              strokeDasharray={!closed ? "0.7 0.5" : undefined}
            />
          );
        })}
        {network.buses.map((bus) => (
          <circle
            key={bus.bus_id}
            cx={bus.position.x}
            cy={bus.position.z}
            r={bus.is_main_grid || bus.is_gfm_bus ? 0.72 : 0.48}
            fill={voltageColor(voltages[bus.bus_id])}
          />
        ))}
      </svg>
      {frame && (
        <div className="mt-2 flex items-center justify-between text-[11px] text-slate-300">
          <span className="truncate">{frame.summary}</span>
          <span
            className={`ml-2 shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] ${
              frame.true_violations.length > 0
                ? "bg-rose-500/20 text-rose-300"
                : "bg-emerald-500/20 text-emerald-300"
            }`}
          >
            {frame.true_violations.length} viol.
          </span>
        </div>
      )}
    </div>
  );
}

export function CompareTab() {
  const libQuery = useQuery({ queryKey: ["library"], queryFn: fetchLibrary });
  const netQuery = useQuery({ queryKey: ["network"], queryFn: fetchNetwork });
  const { setSelectedEpisodeId, setActiveTab } = useDemoStore();

  const pairs = new Map<string, { B2?: LibraryEntry; B5?: LibraryEntry }>();
  for (const ep of libQuery.data?.episodes ?? []) {
    const entry = pairs.get(ep.pair_id) ?? {};
    if (ep.system_id === "B2") entry.B2 = ep;
    if (ep.system_id === "B5") entry.B5 = ep;
    pairs.set(ep.pair_id, entry);
  }
  const pairList = Array.from(pairs.entries());
  const defaultPairId =
    pairList.find(([, p]) => p.B2 && p.B5 && p.B2.unsafe_actions > 0 && p.B5.unsafe_actions === 0)?.[0] ??
    pairList[0]?.[0] ??
    null;

  const [selectedPairId, setSelectedPairId] = useState<string | null>(null);
  const activePairId = selectedPairId ?? defaultPairId;
  const activePair = activePairId ? pairs.get(activePairId) : undefined;

  const b2Query = useQuery({
    queryKey: ["episode", activePair?.B2?.episode_id],
    queryFn: () => fetchEpisodeBundle(activePair!.B2!.episode_id),
    enabled: Boolean(activePair?.B2?.episode_id),
  });
  const b5Query = useQuery({
    queryKey: ["episode", activePair?.B5?.episode_id],
    queryFn: () => fetchEpisodeBundle(activePair!.B5!.episode_id),
    enabled: Boolean(activePair?.B5?.episode_id),
  });

  const [syncFrame, setSyncFrame] = useState(0);
  const [playing, setPlaying] = useState(false);

  const maxFrame = Math.max(
    0,
    (b2Query.data?.frames.frames.length ?? 1) - 1,
    (b5Query.data?.frames.frames.length ?? 1) - 1,
  );

  useEffect(() => {
    if (!playing || maxFrame === 0) return;
    const id = window.setInterval(() => {
      setSyncFrame((curr) => {
        if (curr >= maxFrame) {
          setPlaying(false);
          return maxFrame;
        }
        return curr + 1;
      });
    }, 850);
    return () => window.clearInterval(id);
  }, [playing, maxFrame]);

  const b2Frames = b2Query.data?.frames.frames ?? [];
  const b5Frames = b5Query.data?.frames.frames ?? [];
  const b2Frame = b2Frames[Math.min(syncFrame, Math.max(0, b2Frames.length - 1))];
  const b5Frame = b5Frames[Math.min(syncFrame, Math.max(0, b5Frames.length - 1))];

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white">
              Synced Dual-Scene Compare: B2 vs B5
            </h2>
            <p className="text-xs text-slate-400">
              One shared clock drives both the unverified planner (<code>B2</code>) and full
              TwinGuard (<code>B5</code>) on the identical seed.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setPlaying(!playing)}
              className="flex items-center gap-1 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
            >
              {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
              {playing ? "Pause" : "Play Both"}
            </button>
            <button
              onClick={() => {
                setPlaying(false);
                setSyncFrame(0);
              }}
              className="rounded-lg border border-slate-700 bg-slate-800 p-1.5 text-slate-200 hover:border-cyan-500"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {netQuery.data && activePair?.B2 && activePair?.B5 && (
          <>
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              <MiniFeeder
                network={netQuery.data}
                frame={b2Frame}
                title={`B2 Unverified (unsafe=${activePair.B2.unsafe_actions})`}
                accent="text-rose-400"
              />
              <MiniFeeder
                network={netQuery.data}
                frame={b5Frame}
                title={`B5 TwinGuard (unsafe=${activePair.B5.unsafe_actions})`}
                accent="text-emerald-400"
              />
            </div>
            <div className="mt-3 flex items-center gap-3">
              <span className="w-16 font-mono text-[11px] text-slate-400">
                {syncFrame + 1}/{maxFrame + 1}
              </span>
              <input
                type="range"
                min={0}
                max={maxFrame}
                value={Math.min(syncFrame, maxFrame)}
                onChange={(e) => {
                  setPlaying(false);
                  setSyncFrame(Number(e.target.value));
                }}
                className="w-full accent-cyan-400"
              />
            </div>
          </>
        )}
      </div>

      <div className="grid gap-3">
        {pairList.map(([pairId, pair]) => {
          const b2 = pair.B2;
          const b5 = pair.B5;
          if (!b2 || !b5) return null;
          const b5Saved = b2.unsafe_actions > 0 && b5.unsafe_actions === 0;
          const isActive = pairId === activePairId;
          return (
            <div
              key={pairId}
              onClick={() => {
                setSelectedPairId(pairId);
                setSyncFrame(0);
                setPlaying(false);
              }}
              className={`cursor-pointer rounded-xl border p-4 transition ${
                isActive
                  ? "border-cyan-400 bg-cyan-500/10"
                  : b5Saved
                    ? "border-emerald-500/40 bg-emerald-500/5 hover:border-emerald-400"
                    : "border-slate-800 bg-[#0f172a] hover:border-slate-600"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-sm font-semibold text-white">
                  {b2.fault_type} · {b2.fault_level} · {b2.proposer} · seed={b2.seed}
                </div>
                <div className="flex items-center gap-2">
                  {b5Saved && (
                    <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                      B5 caught unsafe B2 action
                    </span>
                  )}
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      setSelectedEpisodeId(b5.episode_id);
                      setActiveTab("live-grid");
                    }}
                    className="text-xs text-cyan-400 hover:underline"
                  >
                    Open B5 in 3D →
                  </button>
                </div>
              </div>
              <div className="mt-2 flex flex-wrap gap-6 text-xs text-slate-300">
                <span>
                  B2 unsafe:{" "}
                  <strong className={b2.unsafe_actions > 0 ? "text-rose-400" : "text-emerald-400"}>
                    {b2.unsafe_actions}
                  </strong>
                </span>
                <span>
                  B5 unsafe:{" "}
                  <strong className={b5.unsafe_actions > 0 ? "text-rose-400" : "text-emerald-400"}>
                    {b5.unsafe_actions}
                  </strong>
                </span>
                <span>Restored: {(b5.restored_load_fraction * 100).toFixed(1)}%</span>
                <span>Time to 90%: {b5.time_to_90_s.toFixed(1)}s</span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
