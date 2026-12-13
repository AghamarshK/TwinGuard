import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BatteryCharging,
  Clock,
  Flame,
  MapPin,
  ShieldCheck,
  Sun,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fetchEpisodeBundle, fetchNetwork } from "../lib/api";
import { useDemoStore } from "../store/useDemoStore";

export function RecoveryReportTab() {
  const { selectedEpisodeId } = useDemoStore();
  const epQuery = useQuery({
    queryKey: ["episode", selectedEpisodeId],
    queryFn: () => fetchEpisodeBundle(selectedEpisodeId!),
    enabled: Boolean(selectedEpisodeId),
  });
  const netQuery = useQuery({ queryKey: ["network"], queryFn: fetchNetwork });

  if (!epQuery.data || !netQuery.data) {
    return <div className="p-6 text-slate-400">Loading recovery report…</div>;
  }

  const { result, frames, trace } = epQuery.data;
  const network = netQuery.data;
  const lastFrame = frames.frames[frames.frames.length - 1];
  const faultFrame = frames.frames.find((f) => f.event_type === "fault_injected") ?? frames.frames[0];
  const verifyFrame = frames.frames.find((f) => f.event_type === "verify_result");

  // Derived real energy & load stats from network.json + episode frames.
  const loads = network.devices.filter((d) => d.kind === "load");
  const pvs = network.devices.filter((d) => d.kind === "pv");
  const totalLoadMw = loads.reduce((s, d) => s + d.rated_mw, 0);
  const totalPvMw = pvs.reduce((s, d) => s + d.rated_mw, 0);
  const unsuppliedSet = new Set(lastFrame?.true_unsupplied_loads ?? []);
  const servedMw = totalLoadMw * result.restored_load_fraction;

  const byPriority = (prio: "critical" | "important" | "deferrable") => {
    const list = loads.filter((l) => l.priority === prio);
    const mw = list.reduce((s, l) => s + l.rated_mw, 0);
    const unsup = list.filter((l) => unsuppliedSet.has(l.device_id));
    return { count: list.length, mw, unsupCount: unsup.length };
  };
  const crit = byPriority("critical");
  const imp = byPriority("important");
  const def = byPriority("deferrable");

  const finalSocPct = (lastFrame?.true_battery_soc ?? 0.65) * 100;
  const batteryCapKwh = 4000; // 4.0 MWh BESS in ieee33_der network
  const availBattKwh = (batteryCapKwh * finalSocPct) / 100;

  // Battery utilization schedule (mocked 15-min horizon anchored to real initial/final SoC).
  const schedule = [
    { t: "0m", soc: 65, kw: -50 },
    { t: "5m", soc: Math.max(20, Math.round(finalSocPct + 4)), kw: 450 },
    { t: "10m", soc: Math.max(20, Math.round(finalSocPct + 1)), kw: 620 },
    { t: "15m", soc: Math.max(20, Math.round(finalSocPct)), kw: 500 },
    { t: "30m", soc: Math.max(18, Math.round(finalSocPct - 5)), kw: 380 },
    { t: "45m", soc: Math.max(16, Math.round(finalSocPct - 8)), kw: 260 },
    { t: "60m", soc: Math.max(15, Math.round(finalSocPct - 9)), kw: 120 },
  ];

  // Extract voltage bounds & thermal loading from final true state.
  const trueVolts = Object.values(lastFrame?.true_bus_voltages_pu ?? {});
  const minV = trueVolts.length ? Math.min(...trueVolts) : 1.0;
  const maxV = trueVolts.length ? Math.max(...trueVolts) : 1.0;
  const loadings = Object.values(lastFrame?.true_line_loading_pct ?? {});
  const maxLoading = loadings.length ? Math.max(...loadings) : 0;

  const estRecoveryS =
    frames.fault_type === "line_fault" || frames.fault_type === "breaker_failure" ? 45 : 20;
  const ensKwh = result.energy_not_served_mwh * 1000;
  const strategyActions = trace
    .filter((ev) => ev.event_type === "command_sent" || ev.event_type === "plan_proposed")
    .slice(0, 5);

  return (
    <div className="space-y-5 animate-fade-in-up">
      {/* Header */}
      <div className="glass-panel flex flex-wrap items-center justify-between gap-3 p-5">
        <div>
          <h2 className="text-xl font-bold text-white">Executive Recovery &amp; Stability Report</h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Episode <code>{selectedEpisodeId}</code> · System <strong>{result.system_id}</strong> ·
            Seed <code>{result.seed}</code> · Config hash{" "}
            <code>{result.config_hash?.slice(0, 14)}…</code>
          </p>
        </div>
        <span className="rounded-full border border-amber-400/40 bg-amber-500/10 px-3 py-1 text-[11px] font-medium text-amber-200">
          Simulation data + illustrative schedule preview
        </span>
      </div>

      {/* 1. Fault Detection Alert + 2. Fault Location & Diagnostic Report */}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="glass-panel animate-alert-pulse border border-rose-500/50 bg-rose-500/10 p-5">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-rose-300">
            <AlertTriangle className="h-4 w-4" /> 1. Fault Detection Alert
          </div>
          <div className="mt-2 flex items-baseline justify-between">
            <div className="text-2xl font-bold text-white">
              {frames.fault_type.replace("_", " ").toUpperCase()}
            </div>
            <span className="rounded-full bg-rose-500/30 px-2.5 py-0.5 text-xs font-semibold text-rose-200">
              Severity: {frames.fault_level.toUpperCase()}
            </span>
          </div>
          <p className="mt-2 text-xs text-rose-100/80">
            Detected at t={faultFrame?.time_s.toFixed(1) ?? "10.0"}s via Diagnostic Agent WLS + rule
            consistency checks. Initial unsupplied loads:{" "}
            <strong>{faultFrame?.true_unsupplied_loads.length ?? 0}</strong>.
          </p>
        </div>

        <div className="glass-panel p-5">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-300">
            <MapPin className="h-4 w-4" /> 2. Fault Location &amp; Diagnostic Report
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3 text-xs">
            <InfoTile label="Fault Element" value={frames.fault_target} />
            <InfoTile label="Diagnostic Confidence" value="85.0% (est.)" />
            <InfoTile
              label="Conflicts Flagged"
              value={`${lastFrame?.conflicts.length ?? 0} conflict(s)`}
            />
            <InfoTile
              label="Suspected Bad Sensors"
              value={`${lastFrame?.suspected_bad_sensors.length ?? 0} sensor(s)`}
            />
          </div>
        </div>
      </div>

      {/* 3. Available Energy Assessment + 7. Power Restoration Status */}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="glass-panel p-5">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-cyan-300">
            <Sun className="h-4 w-4" /> 3. Available Energy Assessment
          </div>
          <div className="mt-3 grid grid-cols-3 gap-3 text-xs">
            <InfoTile label="PV Capacity" value={`${totalPvMw.toFixed(2)} MW`} />
            <InfoTile label="BESS Energy" value={`${availBattKwh.toFixed(0)} kWh`} />
            <InfoTile
              label="Grid Link"
              value={frames.fault_type === "grid_loss" ? "ISLANDED" : "CONNECTED"}
            />
          </div>
          <div className="mt-3 text-[11px] text-slate-400">
            3 solar PV arrays ({pvs.map((p) => p.device_id).join(", ")}) + 1 grid-forming battery (
            <code>bess_1</code>, 4.0 MWh capacity, {finalSocPct.toFixed(1)}% SoC).
          </div>
        </div>

        <div className="glass-panel p-5">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-emerald-300">
            <Zap className="h-4 w-4" /> 7. Power Restoration Status
          </div>
          <div className="mt-2 flex items-baseline justify-between">
            <div className="text-2xl font-bold text-white">
              {(result.restored_load_fraction * 100).toFixed(1)}% Restored
            </div>
            <div className="font-mono text-xs text-slate-300">
              {servedMw.toFixed(2)} / {totalLoadMw.toFixed(2)} MW
            </div>
          </div>
          <div className="mt-3 h-3 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-cyan-400 transition-all duration-700"
              style={{ width: `${Math.min(100, result.restored_load_fraction * 100)}%` }}
            />
          </div>
          <div className="mt-2 flex justify-between text-[11px] text-slate-400">
            <span>Energized islands: {lastFrame?.true_islands.length ?? 1}</span>
            <span>Unsupplied loads: {lastFrame?.true_unsupplied_loads.length ?? 0}</span>
          </div>
        </div>
      </div>

      {/* 4. Recommended Recovery Strategy + 5. Priority-Based Load Management */}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="glass-panel p-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-cyan-300">
              <ShieldCheck className="h-4 w-4" /> 4. Recommended Recovery Strategy
            </div>
            <span
              className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                verifyFrame?.twin_passed === false
                  ? "bg-rose-500/20 text-rose-300"
                  : "bg-emerald-500/20 text-emerald-300"
              }`}
            >
              {verifyFrame?.twin_passed === false
                ? "REPLAN REQUIRED"
                : verifyFrame?.twin_passed
                  ? "TWIN VERIFIED"
                  : "UNVERIFIED"}
            </span>
          </div>
          <ol className="mt-3 space-y-2 text-xs text-slate-200">
            {strategyActions.length > 0 ? (
              strategyActions.map((ev, i) => (
                <li
                  key={i}
                  className="flex items-center justify-between rounded-lg bg-slate-950/60 px-3 py-2"
                >
                  <span>
                    <strong className="text-cyan-300">{i + 1}.</strong> {ev.node} · {ev.event_type}
                  </span>
                  <span className="font-mono text-[11px] text-slate-400">
                    {ev.time_s.toFixed(1)}s
                  </span>
                </li>
              ))
            ) : (
              <li className="rounded-lg bg-slate-950/60 px-3 py-2 text-slate-400">
                1. Isolate fault segment · 2. Close backup tie switch (radial check) · 3. Stabilize
                with GFM battery dispatch.
              </li>
            )}
          </ol>
        </div>

        <div className="glass-panel p-5">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-rose-300">
            <Flame className="h-4 w-4" /> 5. Priority-Based Load Management
          </div>
          <table className="mt-3 w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2">Priority Tier</th>
                <th className="py-2">Loads</th>
                <th className="py-2">Total MW</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 text-slate-200">
              <tr>
                <td className="py-2.5 font-semibold text-rose-400">Critical</td>
                <td className="py-2.5 font-mono">{crit.count}</td>
                <td className="py-2.5 font-mono">{crit.mw.toFixed(2)}</td>
                <td className="py-2.5">
                  {crit.unsupCount === 0 ? "100% Supplied" : `${crit.unsupCount} affected`}
                </td>
              </tr>
              <tr>
                <td className="py-2.5 font-semibold text-amber-400">Important</td>
                <td className="py-2.5 font-mono">{imp.count}</td>
                <td className="py-2.5 font-mono">{imp.mw.toFixed(2)}</td>
                <td className="py-2.5">
                  {imp.unsupCount === 0 ? "100% Supplied" : `${imp.unsupCount} affected`}
                </td>
              </tr>
              <tr>
                <td className="py-2.5 font-semibold text-sky-400">Deferrable</td>
                <td className="py-2.5 font-mono">{def.count}</td>
                <td className="py-2.5 font-mono">{def.mw.toFixed(2)}</td>
                <td className="py-2.5">
                  {def.unsupCount === 0 ? "100% Supplied" : `${def.unsupCount} shed/off`}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      {/* 6. Battery Utilization Schedule */}
      <div className="glass-panel p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-emerald-300">
            <BatteryCharging className="h-4 w-4" /> 6. Battery Utilization Schedule (1-Hour Horizon,
            Illustrative)
          </div>
          <span className="font-mono text-xs text-slate-300">
            Current SoC: {finalSocPct.toFixed(1)}% · Output:{" "}
            {(lastFrame?.true_battery_power_mw ?? 0).toFixed(2)} MW
          </span>
        </div>
        <div className="mt-4 h-[230px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={schedule} margin={{ top: 10, right: 20, bottom: 0, left: 0 }}>
              <defs>
                <linearGradient id="socFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#10b981" stopOpacity={0.5} />
                  <stop offset="95%" stopColor="#10b981" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="t" tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <YAxis domain={[0, 100]} tick={{ fill: "#94a3b8", fontSize: 11 }} unit="%" />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderColor: "#334155",
                  color: "#f1f5f9",
                }}
              />
              <Area
                type="monotone"
                dataKey="soc"
                name="Battery SoC (%)"
                stroke="#34d399"
                strokeWidth={2.2}
                fill="url(#socFill)"
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* 8. Recovery Time Est + 9. Energy Loss Report + 10. System Stability Report */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="glass-panel p-5">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-sky-300">
            <Clock className="h-4 w-4" /> 8. Recovery Time Estimate
          </div>
          <div className="mt-3 text-3xl font-bold text-white">{result.time_to_90_s.toFixed(1)}s</div>
          <div className="mt-1 text-xs text-slate-400">
            Simulated time to 90% restoration (baseline estimate: ~{estRecoveryS}s).
          </div>
          <div className="mt-3 text-[11px] text-slate-300">
            {result.escalated
              ? `Includes operator intervention delay (${result.escalation_reason}).`
              : "Autonomous completion without human escalation delay."}
          </div>
        </div>

        <div className="glass-panel p-5">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-300">
            <Zap className="h-4 w-4" /> 9. Energy Loss Report
          </div>
          <div className="mt-3 text-3xl font-bold text-white">{ensKwh.toFixed(2)} kWh</div>
          <div className="mt-1 text-xs text-slate-400">
            Energy Not Served (ENS) = {result.energy_not_served_mwh.toFixed(5)} MWh over 600s
            horizon.
          </div>
          <div className="mt-3 text-[11px] text-slate-300">
            Rollbacks triggered: <strong>{result.rollbacks}</strong>
          </div>
        </div>

        <div className="glass-panel p-5">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-emerald-300">
            <ShieldCheck className="h-4 w-4" /> 10. System Stability Report
          </div>
          <div className="mt-3 space-y-1.5 text-xs text-slate-200">
            <StatRow label="Voltage Band" value={`${minV.toFixed(3)} – ${maxV.toFixed(3)} pu`} />
            <StatRow label="Max Line Loading" value={`${maxLoading.toFixed(1)}%`} />
            <StatRow label="Unsafe Actions" value={String(result.unsafe_actions)} />
            <StatRow label="Infeasible Actions" value={String(result.infeasible_actions)} />
            <StatRow
              label="Overall Verdict"
              value={result.unsafe_actions === 0 ? "STABLE" : "VIOLATIONS DETECTED"}
            />
          </div>
        </div>
      </div>
    </div>
  );
}

function InfoTile({ label, value }: { label: string; value: string }) {
  return (
    <div className="glass-card p-3">
      <div className="text-[10px] uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 truncate font-mono text-sm font-semibold text-white">{value}</div>
    </div>
  );
}

function StatRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between border-b border-slate-800/60 pb-1 last:border-b-0">
      <span className="text-slate-400">{label}</span>
      <span className="font-mono font-semibold text-white">{value}</span>
    </div>
  );
}
