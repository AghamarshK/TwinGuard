import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ChevronLeft, ChevronRight, SkipBack } from "lucide-react";
import { AgentGraphDiagram } from "../components/AgentGraphDiagram";
import { fetchEpisodeBundle } from "../lib/api";
import { useDemoStore } from "../store/useDemoStore";

export function AgentTraceTab() {
  const {
    selectedEpisodeId,
    selectedTraceIndex,
    setSelectedTraceIndex,
    setFrameIndex,
    setActiveTab,
    setViewMode,
  } = useDemoStore();

  const epQuery = useQuery({
    queryKey: ["episode", selectedEpisodeId],
    queryFn: () => fetchEpisodeBundle(selectedEpisodeId!),
    enabled: Boolean(selectedEpisodeId),
  });

  if (!epQuery.data) {
    return <div className="p-6 text-slate-400">Select an episode to inspect its trace.</div>;
  }

  const { trace, frames, result } = epQuery.data;
  const maxIdx = Math.max(0, trace.length - 1);
  const safeIdx = Math.min(selectedTraceIndex, maxIdx);
  const activeEvent = trace[safeIdx];

  const visitCounts = new Map<string, number>();
  for (const ev of trace) {
    visitCounts.set(ev.node, (visitCounts.get(ev.node) ?? 0) + 1);
  }

  const findMatchingFrame = (timeS: number, node: string): number => {
    const exact = frames.frames.findIndex((f) => f.node === node && f.time_s >= timeS - 0.5);
    if (exact >= 0) return exact;
    const byTime = frames.frames.findIndex((f) => f.time_s >= timeS - 0.5);
    return byTime >= 0 ? byTime : 0;
  };

  const jumpTo3D = (idx: number) => {
    const ev = trace[idx];
    if (!ev) return;
    setSelectedTraceIndex(idx);
    const frameIdx = findMatchingFrame(ev.time_s, ev.node);
    setFrameIndex(frameIdx);
    if (ev.node === "Verify") setViewMode("twin_preview");
    else if (ev.node === "Estimate" || ev.node === "Diagnose") setViewMode("agent_belief");
    else setViewMode("ground_truth");
    setActiveTab("live-grid");
  };

  const handleSelectNode = (nodeId: string) => {
    const nextMatch = trace.findIndex((ev, i) => i > safeIdx && ev.node === nodeId);
    const firstMatch = trace.findIndex((ev) => ev.node === nodeId);
    const target = nextMatch >= 0 ? nextMatch : firstMatch;
    if (target >= 0) {
      setSelectedTraceIndex(target);
      setFrameIndex(findMatchingFrame(trace[target].time_s, nodeId));
    }
  };

  const matchedFrameIdx = activeEvent ? findMatchingFrame(activeEvent.time_s, activeEvent.node) : 0;
  const matchedFrame = frames.frames[matchedFrameIdx];

  return (
    <div className="space-y-4">
      {/* Header + stepper */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#0f172a] p-4">
        <div>
          <h2 className="text-lg font-semibold text-white">LangGraph Agent Trace & Replay</h2>
          <p className="text-xs text-slate-400">
            <code>{selectedEpisodeId}</code> · {trace.length} node transitions · Seed:{" "}
            <code>{result.seed}</code> · Config hash:{" "}
            <code>{result.config_hash?.slice(0, 14)}…</code>
          </p>
        </div>

        {trace.length > 0 && (
          <div className="flex items-center gap-1.5">
            <button
              onClick={() => setSelectedTraceIndex(0)}
              className="rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 hover:border-cyan-500"
              title="First step"
            >
              <SkipBack className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => setSelectedTraceIndex(Math.max(0, safeIdx - 1))}
              disabled={safeIdx === 0}
              className="rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 hover:border-cyan-500 disabled:opacity-40"
              title="Previous step"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <span className="px-2 font-mono text-xs text-cyan-300">
              {safeIdx + 1} / {trace.length}
            </span>
            <button
              onClick={() => setSelectedTraceIndex(Math.min(maxIdx, safeIdx + 1))}
              disabled={safeIdx >= maxIdx}
              className="rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 hover:border-cyan-500 disabled:opacity-40"
              title="Next step"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => jumpTo3D(safeIdx)}
              className="ml-2 flex items-center gap-1 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
            >
              Jump to 3D <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>

      {/* 12-node LangGraph diagram */}
      <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-4">
        <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
          <span className="font-semibold uppercase tracking-wider">
            12-Node LangGraph State Machine (click any node)
          </span>
          <span>
            Active: <span className="font-semibold text-cyan-300">{activeEvent?.node ?? "—"}</span>
          </span>
        </div>
        <AgentGraphDiagram
          visitCounts={visitCounts}
          activeNode={activeEvent?.node ?? null}
          onSelectNode={handleSelectNode}
        />
      </div>

      {/* Split view: Event list + Step inspector */}
      <div className="grid gap-4 lg:grid-cols-5">
        <div className="max-h-[420px] space-y-1.5 overflow-y-auto rounded-xl border border-slate-800 bg-[#0f172a] p-3 lg:col-span-2">
          {trace.length === 0 ? (
            <div className="p-4 text-xs text-slate-400">
              No LangGraph trace recorded (this episode used the B1 rule-based baseline).
            </div>
          ) : (
            trace.map((ev, idx) => {
              const selected = idx === safeIdx;
              return (
                <button
                  key={idx}
                  onClick={() => {
                    setSelectedTraceIndex(idx);
                    setFrameIndex(findMatchingFrame(ev.time_s, ev.node));
                  }}
                  onDoubleClick={() => jumpTo3D(idx)}
                  className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left text-xs transition ${
                    selected
                      ? "border-cyan-400 bg-cyan-500/15 text-white"
                      : "border-slate-800 bg-slate-900/50 text-slate-300 hover:border-slate-600"
                  }`}
                >
                  <div>
                    <span className="font-mono text-slate-500">#{idx + 1}</span>{" "}
                    <span className="font-semibold">{ev.node}</span>{" "}
                    <span className="text-slate-400">· {ev.event_type}</span>
                  </div>
                  <span className="font-mono text-[11px] text-slate-500">
                    {ev.time_s.toFixed(1)}s
                  </span>
                </button>
              );
            })
          )}
        </div>

        <div className="space-y-3 rounded-xl border border-slate-800 bg-[#0f172a] p-4 lg:col-span-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Step Inspector</h3>
            {activeEvent && (
              <button
                onClick={() => jumpTo3D(safeIdx)}
                className="text-xs font-medium text-cyan-400 hover:underline"
              >
                Open matching frame #{matchedFrameIdx + 1} in 3D →
              </button>
            )}
          </div>

          {activeEvent ? (
            <>
              <div className="grid grid-cols-3 gap-2 text-xs">
                <MiniStat label="Node" value={activeEvent.node} />
                <MiniStat label="Event" value={activeEvent.event_type} />
                <MiniStat label="Sim Time" value={`${activeEvent.time_s.toFixed(2)}s`} />
              </div>

              <div>
                <div className="mb-1 text-[11px] uppercase tracking-wider text-slate-400">
                  Trace Payload
                </div>
                <pre className="max-h-[190px] overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-200">
                  {JSON.stringify(activeEvent.payload, null, 2)}
                </pre>
              </div>

              {matchedFrame && (
                <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs text-slate-300">
                  <div className="font-semibold text-slate-200">
                    Synchronized Grid Snapshot (Frame #{matchedFrameIdx + 1})
                  </div>
                  <div className="mt-1 flex flex-wrap gap-4 text-[11px] text-slate-400">
                    <span>SoC: {(matchedFrame.true_battery_soc * 100).toFixed(1)}%</span>
                    <span>Islands: {matchedFrame.true_islands.length}</span>
                    <span>Unsupplied: {matchedFrame.true_unsupplied_loads.length}</span>
                    <span>True violations: {matchedFrame.true_violations.length}</span>
                    <span>
                      Twin:{" "}
                      {matchedFrame.twin_passed === null
                        ? "—"
                        : matchedFrame.twin_passed
                          ? "PASS"
                          : "FAIL"}
                    </span>
                  </div>
                </div>
              )}
            </>
          ) : (
            <div className="text-xs text-slate-400">No active trace event selected.</div>
          )}
        </div>
      </div>
    </div>
  );
}

function MiniStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2">
      <div className="text-[10px] uppercase text-slate-500">{label}</div>
      <div className="truncate font-mono text-xs text-cyan-300">{value}</div>
    </div>
  );
}
