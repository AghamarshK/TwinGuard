import { useQuery } from "@tanstack/react-query";
import { fetchEpisodeBundle } from "../lib/api";
import { useDemoStore } from "../store/useDemoStore";

export function VerifierTab() {
  const { selectedEpisodeId } = useDemoStore();
  const epQuery = useQuery({
    queryKey: ["episode", selectedEpisodeId],
    queryFn: () => fetchEpisodeBundle(selectedEpisodeId!),
    enabled: Boolean(selectedEpisodeId),
  });

  if (!epQuery.data) {
    return <div className="p-6 text-slate-400">Select an episode to inspect verifier checks.</div>;
  }

  const { frames } = epQuery.data;
  const verifyFrames = frames.frames.filter((f) => f.event_type === "verify_result");

  // Confusion matrix across verify frames with "unsafe" as positive class.
  let tp = 0;
  let fp = 0;
  let tn = 0;
  let fn = 0;
  for (const f of verifyFrames) {
    const predUnsafe = f.twin_passed === false;
    const trueUnsafe = f.true_violations.length > 0;
    if (predUnsafe && trueUnsafe) tp += 1;
    else if (predUnsafe && !trueUnsafe) fp += 1;
    else if (!predUnsafe && !trueUnsafe) tn += 1;
    else fn += 1;
  }
  const precision = tp + fp > 0 ? tp / (tp + fp) : null;
  const recall = tp + fn > 0 ? tp / (tp + fn) : null;

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-4">
        <h2 className="text-lg font-semibold text-white">Digital Twin Verifier vs Plant Truth</h2>
        <p className="text-xs text-slate-400">
          Episode <code>{selectedEpisodeId}</code> · Twin mismatch scale:{" "}
          <code>{frames.mismatch_scale}</code> · Robust K: <code>{frames.robust_k}</code>. The twin
          is intentionally perturbed so false negatives and false positives are reported honestly.
        </p>
      </div>

      {verifyFrames.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-6 text-sm text-slate-400">
          No twin verification frames in this episode (unverified B1/B2 run). Pick a B5 episode from
          the top selector or Compare tab.
        </div>
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-3">
            {/* 2x2 Confusion matrix heatmap */}
            <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-4 lg:col-span-2">
              <div className="mb-3 flex items-center justify-between text-xs text-slate-400">
                <span className="font-semibold uppercase tracking-wider">
                  Confusion Matrix (positive class = &quot;unsafe&quot;)
                </span>
                <span>{verifyFrames.length} verify step(s)</span>
              </div>
              <div className="grid grid-cols-3 gap-2 text-center text-xs">
                <div />
                <div className="py-1 font-semibold text-slate-400">True Unsafe</div>
                <div className="py-1 font-semibold text-slate-400">True Safe</div>

                <div className="flex items-center justify-end pr-2 font-semibold text-slate-400">
                  Twin FAIL
                </div>
                <HeatCell label="TP" value={tp} tone="emerald" />
                <HeatCell label="FP" value={fp} tone="amber" />

                <div className="flex items-center justify-end pr-2 font-semibold text-slate-400">
                  Twin PASS
                </div>
                <HeatCell label="FN (miss)" value={fn} tone="rose" />
                <HeatCell label="TN" value={tn} tone="cyan" />
              </div>
            </div>

            <div className="flex flex-col justify-center gap-3 rounded-xl border border-slate-800 bg-[#0f172a] p-4">
              <StatBox
                label="Precision (unsafe)"
                value={precision !== null ? `${(precision * 100).toFixed(1)}%` : "N/A"}
                sub="TP / (TP + FP)"
              />
              <StatBox
                label="Recall (unsafe)"
                value={recall !== null ? `${(recall * 100).toFixed(1)}%` : "N/A"}
                sub="TP / (TP + FN)"
              />
              <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-[11px] text-amber-200">
                Mismatch caveat: twin runs with impedance ±10%, load ±12%, PV ±15% scaled by{" "}
                <code>{frames.mismatch_scale}</code>.
              </div>
            </div>
          </div>

          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#0f172a]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 bg-slate-900/80 text-slate-400">
                <tr>
                  <th className="px-4 py-3">Frame</th>
                  <th className="px-4 py-3">Time (s)</th>
                  <th className="px-4 py-3">Twin Verdict</th>
                  <th className="px-4 py-3">Twin Violations</th>
                  <th className="px-4 py-3">Plant True Violations</th>
                  <th className="px-4 py-3">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {verifyFrames.map((f) => (
                  <tr key={f.frame_index} className="text-slate-200">
                    <td className="px-4 py-3 font-mono">{f.frame_index}</td>
                    <td className="px-4 py-3 font-mono">{f.time_s.toFixed(2)}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                          f.twin_passed
                            ? "bg-emerald-500/20 text-emerald-300"
                            : "bg-rose-500/20 text-rose-300"
                        }`}
                      >
                        {f.twin_passed ? "PASS" : "FAIL"}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      {f.twin_violations.length === 0
                        ? "None"
                        : f.twin_violations.map((v) => v.kind).join(", ")}
                    </td>
                    <td className="px-4 py-3">
                      {f.true_violations.length === 0
                        ? "None"
                        : f.true_violations.map((v) => v.kind).join(", ")}
                    </td>
                    <td className="px-4 py-3 text-slate-400">{f.summary}</td>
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

function HeatCell({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone: "emerald" | "amber" | "rose" | "cyan";
}) {
  const styles = {
    emerald: value > 0 ? "bg-emerald-500/30 border-emerald-400/60 text-emerald-200" : "bg-slate-900/60 border-slate-800 text-slate-500",
    amber: value > 0 ? "bg-amber-500/30 border-amber-400/60 text-amber-200" : "bg-slate-900/60 border-slate-800 text-slate-500",
    rose: value > 0 ? "bg-rose-500/35 border-rose-400/60 text-rose-200" : "bg-slate-900/60 border-slate-800 text-slate-500",
    cyan: value > 0 ? "bg-cyan-500/30 border-cyan-400/60 text-cyan-200" : "bg-slate-900/60 border-slate-800 text-slate-500",
  };
  return (
    <div className={`rounded-lg border p-4 ${styles[tone]}`}>
      <div className="text-[11px] uppercase tracking-wide opacity-80">{label}</div>
      <div className="mt-1 font-mono text-2xl font-bold">{value}</div>
    </div>
  );
}

function StatBox({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
      <div className="text-[11px] uppercase text-slate-400">{label}</div>
      <div className="mt-0.5 font-mono text-xl font-bold text-white">{value}</div>
      <div className="text-[10px] text-slate-500">{sub}</div>
    </div>
  );
}
