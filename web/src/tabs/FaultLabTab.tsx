import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { startLiveRun } from "../lib/api";
import { useDemoStore } from "../store/useDemoStore";
import type { LiveRunRequest } from "../types/contracts";

export function FaultLabTab() {
  const [form, setForm] = useState<LiveRunRequest>({
    seed: 10002,
    system_id: "B5",
    fault_type: "line_fault",
    fault_level: "medium",
    proposer: "noisy",
    mismatch_scale: 1.0,
    robust_k: 1,
    operator_delay_s: 60,
  });
  const [status, setStatus] = useState<string>("");
  const [running, setRunning] = useState(false);
  const { setSelectedEpisodeId, setActiveTab } = useDemoStore();
  const queryClient = useQueryClient();

  const handleRun = async () => {
    setRunning(true);
    setStatus("Launching live episode via FastAPI worker…");
    try {
      const { run_id, ws_url } = await startLiveRun(form);
      const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
      const ws = new WebSocket(`${protocol}//${window.location.host}${ws_url}`);
      ws.onmessage = (event) => {
        const msg = JSON.parse(event.data) as { type: string; frame?: { node: string }; error?: string };
        if (msg.type === "frame" && msg.frame) {
          setStatus(`Streaming ${run_id}: node=${msg.frame.node}…`);
        } else if (msg.type === "complete") {
          setStatus(`Completed ${run_id}! Opening Live Grid…`);
          setRunning(false);
          queryClient.invalidateQueries({ queryKey: ["episode", run_id] });
          setSelectedEpisodeId(run_id);
          setActiveTab("live-grid");
          ws.close();
        } else if (msg.type === "error") {
          setStatus(`Error: ${msg.error ?? "unknown"}`);
          setRunning(false);
          ws.close();
        }
      };
      ws.onerror = () => {
        setStatus("WebSocket unavailable. Start FastAPI backend or pick a curated episode.");
        setRunning(false);
      };
    } catch (err) {
      setStatus(
        err instanceof Error
          ? `${err.message}. Ensure FastAPI backend is running on port 8000.`
          : "Live run failed.",
      );
      setRunning(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl rounded-xl border border-slate-800 bg-[#0f172a] p-6">
      <h2 className="text-lg font-semibold text-white">Fault Lab (Live Simulation Run)</h2>
      <p className="mt-1 text-xs text-slate-400">
        Triggers <code>POST /api/runs</code> and streams frames over <code>WS /ws/runs/&#123;id&#125;</code>.
      </p>

      <div className="mt-5 grid gap-4 sm:grid-cols-2 text-sm">
        <Field label="Seed">
          <input
            type="number"
            value={form.seed}
            onChange={(e) => setForm({ ...form, seed: Number(e.target.value) })}
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
          />
        </Field>
        <Field label="System">
          <select
            value={form.system_id}
            onChange={(e) =>
              setForm({ ...form, system_id: e.target.value as LiveRunRequest["system_id"] })
            }
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
          >
            {["B1", "B2", "B3", "B4", "B5"].map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Fault Type">
          <select
            value={form.fault_type}
            onChange={(e) =>
              setForm({ ...form, fault_type: e.target.value as LiveRunRequest["fault_type"] })
            }
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
          >
            {["line_fault", "breaker_failure", "pv_trip", "battery_derate", "grid_loss"].map(
              (ft) => (
                <option key={ft} value={ft}>
                  {ft}
                </option>
              ),
            )}
          </select>
        </Field>
        <Field label="Fault Level">
          <select
            value={form.fault_level}
            onChange={(e) =>
              setForm({ ...form, fault_level: e.target.value as LiveRunRequest["fault_level"] })
            }
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
          >
            {["none", "low", "medium", "high"].map((lvl) => (
              <option key={lvl} value={lvl}>
                {lvl}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Proposer">
          <select
            value={form.proposer}
            onChange={(e) =>
              setForm({ ...form, proposer: e.target.value as LiveRunRequest["proposer"] })
            }
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
          >
            {["heuristic", "noisy", "llm"].map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Robust K">
          <select
            value={form.robust_k}
            onChange={(e) => setForm({ ...form, robust_k: Number(e.target.value) })}
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
          >
            {[1, 3, 5].map((k) => (
              <option key={k} value={k}>
                K={k}
              </option>
            ))}
          </select>
        </Field>
        <Field label={`Twin Mismatch Scale: ${form.mismatch_scale.toFixed(1)}`}>
          <input
            type="range"
            min={0}
            max={2}
            step={0.1}
            value={form.mismatch_scale}
            onChange={(e) => setForm({ ...form, mismatch_scale: Number(e.target.value) })}
            className="w-full accent-cyan-400"
          />
        </Field>
        <Field label={`Operator Delay: ${form.operator_delay_s}s`}>
          <input
            type="range"
            min={0}
            max={180}
            step={30}
            value={form.operator_delay_s}
            onChange={(e) => setForm({ ...form, operator_delay_s: Number(e.target.value) })}
            className="w-full accent-cyan-400"
          />
        </Field>
      </div>

      <button
        onClick={handleRun}
        disabled={running}
        className="mt-6 w-full rounded-lg bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
      >
        {running ? "Running…" : "Run Live Episode"}
      </button>

      {status && (
        <div className="mt-4 rounded-lg border border-slate-700 bg-slate-950/70 p-3 font-mono text-xs text-slate-300">
          {status}
        </div>
      )}
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1">
      <span className="text-xs font-medium text-slate-400">{label}</span>
      {children}
    </label>
  );
}
