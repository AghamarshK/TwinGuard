import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ErrorBar,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchExperiment } from "../lib/api";

const RQ_IDS = ["rq1", "rq2", "rq3", "rq4", "rq5", "rq6"] as const;
const METRICS = [
  ["unsafe_actions", "Unsafe actions / ep"],
  ["restored_load_fraction", "Restored load fraction"],
  ["time_to_90_s", "Time to 90% (s)"],
  ["escalated", "Escalation rate"],
] as const;

export function ExperimentsTab() {
  const [rqId, setRqId] = useState<(typeof RQ_IDS)[number]>("rq1");
  const [metric, setMetric] = useState<(typeof METRICS)[number][0]>("unsafe_actions");
  const query = useQuery({ queryKey: ["exp", rqId], queryFn: () => fetchExperiment(rqId) });

  const metricLabel = METRICS.find(([k]) => k === metric)?.[1] ?? metric;
  const rows = (query.data?.metrics ?? [])
    .filter((m) => m.metric === metric)
    .map((m) => ({
      label: Object.entries(m.group)
        .map(([k, v]) => `${k.replace("_id", "")}=${v}`)
        .join(" · "),
      mean: m.mean,
      ci_low: m.ci_low,
      ci_high: m.ci_high,
      error: [Math.max(0, m.mean - m.ci_low), Math.max(0, m.ci_high - m.mean)] as [number, number],
      n_samples: m.n_samples,
    }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#0f172a] p-4">
        <div className="flex flex-wrap gap-1.5">
          {RQ_IDS.map((id) => (
            <button
              key={id}
              onClick={() => setRqId(id)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold uppercase transition ${
                rqId === id
                  ? "bg-cyan-500 text-slate-950"
                  : "border border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500"
              }`}
            >
              {id}
            </button>
          ))}
        </div>

        <select
          value={metric}
          onChange={(e) => setMetric(e.target.value as (typeof METRICS)[number][0])}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200"
        >
          {METRICS.map(([k, lbl]) => (
            <option key={k} value={k}>
              {lbl}
            </option>
          ))}
        </select>

        {query.data && (
          <div className="text-xs text-slate-400">
            Seeds: <code>{query.data.seed_range}</code> · Hash:{" "}
            <code>{query.data.config_hash.slice(0, 16)}…</code>
          </div>
        )}
      </div>

      {query.data && (
        <>
          <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
            <h2 className="text-lg font-semibold text-white">
              {query.data.rq_id.toUpperCase()}: {query.data.title}
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              {metricLabel} (quasi-static simulation, 95% percentile bootstrap CIs).
            </p>
            <div className="mt-4 h-[310px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rows} margin={{ top: 12, right: 20, bottom: 24, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="label" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                  <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#334155",
                      color: "#f1f5f9",
                    }}
                  />
                  <Bar dataKey="mean" fill="#22d3ee" radius={[6, 6, 0, 0]}>
                    <ErrorBar dataKey="error" width={6} strokeWidth={1.6} stroke="#f8fafc" />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#0f172a]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 bg-slate-900/80 text-slate-400">
                <tr>
                  <th className="px-4 py-3">Condition</th>
                  <th className="px-4 py-3">Mean ({metricLabel})</th>
                  <th className="px-4 py-3">95% Bootstrap CI</th>
                  <th className="px-4 py-3">Episodes (n)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {rows.map((row) => (
                  <tr key={row.label} className="text-slate-200">
                    <td className="px-4 py-3 font-medium">{row.label}</td>
                    <td className="px-4 py-3 font-mono">{row.mean.toFixed(4)}</td>
                    <td className="px-4 py-3 font-mono text-slate-400">
                      [{row.ci_low.toFixed(4)}, {row.ci_high.toFixed(4)}]
                    </td>
                    <td className="px-4 py-3 font-mono">{row.n_samples}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
