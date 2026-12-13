import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { fetchExperiment, fetchLibrary } from "../lib/api";
import { useDemoStore } from "../store/useDemoStore";

const ARCH_BLOCKS = [
  {
    id: "scenario",
    title: "Scenario Layer",
    role: "Seeded load/solar traces, 5 fault types (line, breaker, PV trip, battery derate, grid loss), and paired eval seeds >= 10000.",
  },
  {
    id: "plant",
    title: "Plant (Ground Truth)",
    role: "SimPy discrete-event clock + pandapower 33-bus AC power flow with actuation delays and stuck breakers. Hidden from the agent.",
  },
  {
    id: "tools",
    title: "Unreliable Telemetry & Tools",
    role: "Injects noise, dropout, stuck-at, bias, delay, timeouts, stale reads, contradictions, and silent failures. Only door into the plant.",
  },
  {
    id: "agent",
    title: "Recovery Agent (LangGraph)",
    role: "12-node state machine: Observe -> Estimate (WLS) -> Diagnose -> Propose -> Verify -> Checkpoint -> Execute -> Confirm -> Rollback/Escalate.",
  },
  {
    id: "twin",
    title: "Perturbed Digital Twin",
    role: "Imperfect copy synced from BeliefState (impedance ±10%, load ±12%, PV ±15%). Verifies every step in order across K perturbed twins.",
  },
  {
    id: "eval",
    title: "Evaluation Harness",
    role: "Compares B1–B5 and Oracle on identical seeds, scoring unsafe/infeasible actions on TRUE plant state with 95% bootstrap CIs.",
  },
];

const CONTRIBUTIONS = [
  { code: "C1", title: "Twin-verified sequences", text: "Checks every step in order so order-dependent violations are caught before execution." },
  { code: "C2", title: "Verification under mismatch", text: "Runs on BeliefState with perturbed parameters and optional K-sample robustness." },
  { code: "C3", title: "Checkpoint & escalation", text: "Saves checkpoints, rolls back mismatches, and escalates unresolved conflicts." },
  { code: "C4", title: "Fault-injection benchmark", text: "Open seeded scenarios and true-state metrics across sensor, tool, and component faults." },
];

export function OverviewTab() {
  const [activeBlock, setActiveBlock] = useState(ARCH_BLOCKS[3]);
  const setActiveTab = useDemoStore((s) => s.setActiveTab);

  const rq1Query = useQuery({ queryKey: ["exp", "rq1"], queryFn: () => fetchExperiment("rq1") });
  const rq5Query = useQuery({ queryKey: ["exp", "rq5"], queryFn: () => fetchExperiment("rq5") });
  const libQuery = useQuery({ queryKey: ["library"], queryFn: fetchLibrary });

  const b2Unsafe = rq1Query.data?.metrics.find(
    (m) => m.group.system_id === "B2" && m.metric === "unsafe_actions",
  );
  const b5Unsafe = rq1Query.data?.metrics.find(
    (m) => m.group.system_id === "B5" && m.metric === "unsafe_actions",
  );
  const k3Unsafe = rq5Query.data?.metrics.find(
    (m) => m.group.robust_k === 3 && m.group.mismatch_scale === 1.0 && m.metric === "unsafe_actions",
  );
  const caughtCount =
    libQuery.data?.episodes.filter((e) => e.highlight_tags.includes("b5_caught_unsafe")).length ?? 0;

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-6">
        <h2 className="text-2xl font-semibold text-white">
          TwinGuard: Verify-Before-Execute Microgrid Recovery
        </h2>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-300">
          When a fault hits a solar + battery microgrid, noisy sensors, contradictory diagnostic
          tools, and stuck breakers make blind execution dangerous. TwinGuard validates every
          proposed step inside an imperfect digital twin before touching the plant, retains
          checkpoints for rollback, and escalates to a human operator when uncertain.
        </p>
        <div className="mt-5 flex flex-wrap gap-3">
          <button
            onClick={() => setActiveTab("live-grid")}
            className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-medium text-slate-950 transition hover:bg-cyan-400"
          >
            Open Live Grid
          </button>
          <button
            onClick={() => setActiveTab("compare")}
            className="rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-sm font-medium text-slate-100 transition hover:border-cyan-500/60"
          >
            Compare B2 vs B5
          </button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="B2 Unsafe / ep (RQ1)"
          value={b2Unsafe ? b2Unsafe.mean.toFixed(3) : "—"}
          sub={b2Unsafe ? `95% CI [${b2Unsafe.ci_low.toFixed(3)}, ${b2Unsafe.ci_high.toFixed(3)}]` : ""}
          tone="rose"
        />
        <KpiCard
          label="B5 TwinGuard Unsafe / ep"
          value={b5Unsafe ? b5Unsafe.mean.toFixed(3) : "—"}
          sub={b5Unsafe ? `95% CI [${b5Unsafe.ci_low.toFixed(3)}, ${b5Unsafe.ci_high.toFixed(3)}]` : ""}
          tone="emerald"
        />
        <KpiCard
          label="K=3 Robust Unsafe / ep (RQ5)"
          value={k3Unsafe ? k3Unsafe.mean.toFixed(3) : "—"}
          sub="At mismatch scale 1.0"
          tone="cyan"
        />
        <KpiCard
          label="Curated B5 Saves"
          value={`${caughtCount} cases`}
          sub={`Out of ${libQuery.data?.episodes.length ?? 0} exported episodes`}
          tone="amber"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 lg:col-span-2">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
            Interactive Architecture (click a block)
          </h3>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {ARCH_BLOCKS.map((block) => {
              const selected = activeBlock.id === block.id;
              return (
                <button
                  key={block.id}
                  onClick={() => setActiveBlock(block)}
                  className={`rounded-lg border p-3 text-left transition ${
                    selected
                      ? "border-cyan-400 bg-cyan-500/10 text-white"
                      : "border-slate-700 bg-slate-900/60 text-slate-300 hover:border-slate-500"
                  }`}
                >
                  <div className="text-sm font-semibold">{block.title}</div>
                </button>
              );
            })}
          </div>
          <div className="mt-4 rounded-lg border border-cyan-500/30 bg-slate-950/60 p-4 text-sm text-slate-200">
            <span className="font-semibold text-cyan-300">{activeBlock.title}:</span>{" "}
            {activeBlock.role}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
            Research Contributions
          </h3>
          <div className="mt-4 space-y-3">
            {CONTRIBUTIONS.map((c) => (
              <div key={c.code} className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 text-xs text-cyan-300">
                    {c.code}
                  </span>
                  {c.title}
                </div>
                <p className="mt-1 text-xs text-slate-400">{c.text}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {rq1Query.data && (
        <div className="text-xs text-slate-500">
          RQ1 source: <code>{rq1Query.data.config_path}</code> · Seeds:{" "}
          <code>{rq1Query.data.seed_range}</code> · Config hash:{" "}
          <code>{rq1Query.data.config_hash.slice(0, 16)}…</code>
        </div>
      )}
    </div>
  );
}

function KpiCard({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: string;
  sub: string;
  tone: "rose" | "emerald" | "cyan" | "amber";
}) {
  const colors = {
    rose: "text-rose-400",
    emerald: "text-emerald-400",
    cyan: "text-cyan-400",
    amber: "text-amber-400",
  };
  return (
    <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-4">
      <div className="text-xs uppercase tracking-wide text-slate-400">{label}</div>
      <div className={`mt-1 text-2xl font-bold ${colors[tone]}`}>{value}</div>
      <div className="mt-1 text-xs text-slate-500">{sub}</div>
    </div>
  );
}
