import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  Bot,
  ChevronLeft,
  Pause,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import { fetchEpisodeBundle, fetchNetwork } from "../lib/api";
import { useDemoStore } from "../store/useDemoStore";

type Actor = "Plant" | "Diagnostic Agent" | "Digital Twin" | "Recovery Agent";

interface WorkflowStage {
  id: number;
  title: string;
  actor: Actor;
  nodeHint: string;
  description: string;
  outputs: string[];
}

function actorStyle(actor: Actor): { badge: string; border: string; glow: string } {
  if (actor === "Diagnostic Agent") {
    return {
      badge: "bg-amber-500/20 text-amber-300 border-amber-400/40",
      border: "border-amber-400/60",
      glow: "bg-amber-500/10",
    };
  }
  if (actor === "Recovery Agent") {
    return {
      badge: "bg-cyan-500/20 text-cyan-300 border-cyan-400/40",
      border: "border-cyan-400/60",
      glow: "bg-cyan-500/10",
    };
  }
  if (actor === "Digital Twin") {
    return {
      badge: "bg-emerald-500/20 text-emerald-300 border-emerald-400/40",
      border: "border-emerald-400/60",
      glow: "bg-emerald-500/10",
    };
  }
  return {
    badge: "bg-rose-500/20 text-rose-300 border-rose-400/40",
    border: "border-rose-400/60",
    glow: "bg-rose-500/10",
  };
}

export function WorkflowTab() {
  const { selectedEpisodeId, setActiveTab, setFrameIndex, setViewMode } = useDemoStore();
  const [currentStep, setCurrentStep] = useState(0);
  const [autoPlay, setAutoPlay] = useState(false);

  const epQuery = useQuery({
    queryKey: ["episode", selectedEpisodeId],
    queryFn: () => fetchEpisodeBundle(selectedEpisodeId!),
    enabled: Boolean(selectedEpisodeId),
  });
  const netQuery = useQuery({ queryKey: ["network"], queryFn: fetchNetwork });

  const ep = epQuery.data;
  const faultType = ep?.frames.fault_type ?? "line_fault";
  const faultTarget = ep?.frames.fault_target ?? "sw_line_5";
  const result = ep?.result;
  const lastFrame = ep?.frames.frames[ep.frames.frames.length - 1];
  const verifyFrame = ep?.frames.frames.find((f) => f.event_type === "verify_result");

  const pvCount = netQuery.data?.devices.filter((d) => d.kind === "pv").length ?? 3;
  const totalLoadMw =
    netQuery.data?.devices
      .filter((d) => d.kind === "load")
      .reduce((s, d) => s + d.rated_mw, 0) ?? 3.715;
  const batterySoc = ((lastFrame?.true_battery_soc ?? 0.65) * 100).toFixed(1);

  const stages: WorkflowStage[] = [
    {
      id: 1,
      title: "Fault Event Hits Microgrid",
      actor: "Plant",
      nodeHint: "SimPy + pandapower",
      description: `A ${faultType.replace("_", " ")} occurs at ${faultTarget}. Downstream feeders may lose power while noisy sensors and tool faults begin affecting telemetry.`,
      outputs: [
        `Fault type: ${faultType}`,
        `Target element: ${faultTarget}`,
        `Initial unsupplied loads: ${ep?.frames.frames[1]?.true_unsupplied_loads.length ?? "—"}`,
      ],
    },
    {
      id: 2,
      title: "Telemetry Read & WLS State Estimation",
      actor: "Diagnostic Agent",
      nodeHint: "Observe → Estimate",
      description:
        "Diagnostic Agent collects noisy sensor readings through the unreliable ToolLayer, runs Weighted Least Squares (WLS) + LNR bad-data screening, and flags conflicting readings.",
      outputs: [
        `Telemetry level: ${ep?.frames.fault_level ?? "medium"}`,
        `Suspected bad sensors: ${lastFrame?.suspected_bad_sensors.length ?? 0}`,
        `Conflicts flagged: ${lastFrame?.conflicts.length ?? 0}`,
      ],
    },
    {
      id: 3,
      title: "Fault Detection Alert & Localization",
      actor: "Diagnostic Agent",
      nodeHint: "Diagnose",
      description:
        "Diagnostic Agent cross-checks diagnostic tool outputs against switch beliefs to rank the most likely fault location with confidence and list impacted loads.",
      outputs: [
        `ALERT: ${faultType.toUpperCase()} detected`,
        `Localized at: ${faultTarget}`,
        `Affected loads: ${lastFrame?.true_unsupplied_loads.length ?? 0} currently unserved`,
      ],
    },
    {
      id: 4,
      title: "Available Energy & Priority Assessment",
      actor: "Recovery Agent",
      nodeHint: "Pre-plan assessment",
      description:
        "Recovery Agent inventories available PV generation, grid-forming battery energy (SoC), and categorizes loads into Critical, Important, and Deferrable tiers.",
      outputs: [
        `Total feeder load: ${totalLoadMw.toFixed(2)} MW`,
        `PV plants online: ${pvCount} units`,
        `Battery SoC: ${batterySoc}% (GFM slack ready)`,
      ],
    },
    {
      id: 5,
      title: "Generate Recovery Strategy",
      actor: "Recovery Agent",
      nodeHint: "Propose",
      description: `Using the ${ep?.frames.proposer ?? "noisy"} proposer, the Recovery Agent generates an ordered sequence of switching, battery dispatch, and optional load-shed actions.`,
      outputs: [
        `Proposer: ${ep?.frames.proposer ?? "—"}`,
        `System mode: ${result?.system_id ?? "—"}`,
        `Trace events generated: ${ep?.trace.length ?? 0}`,
      ],
    },
    {
      id: 6,
      title: "Step-by-Step Digital Twin Verification",
      actor: "Digital Twin",
      nodeHint: "Verify (perturbed twin)",
      description:
        "Before touching the real plant, every action is simulated IN ORDER inside a perturbed digital twin (mismatch scale " +
        `${ep?.frames.mismatch_scale ?? 1.0}, K=${ep?.frames.robust_k ?? 1}). Order-dependent violations and overloads are caught here.`,
      outputs: [
        `Twin verdict: ${
          verifyFrame?.twin_passed === undefined || verifyFrame?.twin_passed === null
            ? "Skipped (unverified baseline)"
            : verifyFrame.twin_passed
              ? "PASS — Safe to execute"
              : "FAIL — Rejected & replanning"
        }`,
        `Twin violations: ${verifyFrame?.twin_violations.length ?? 0}`,
        `Mismatch scale: ${ep?.frames.mismatch_scale ?? 1.0}`,
      ],
    },
    {
      id: 7,
      title: "Checkpoint & Execute One Step",
      actor: "Recovery Agent",
      nodeHint: "Checkpoint → Execute",
      description:
        "Recovery Agent saves a rollback checkpoint, sends exactly ONE command through the unreliable tool layer, and waits for actuation delay.",
      outputs: [
        `Unsafe actions (true plant): ${result?.unsafe_actions ?? 0}`,
        `Infeasible actions: ${result?.infeasible_actions ?? 0}`,
        `Rollbacks used: ${result?.rollbacks ?? 0}`,
      ],
    },
    {
      id: 8,
      title: "Confirm Result, Rollback or Escalate",
      actor: "Recovery Agent",
      nodeHint: "Confirm → Done / Escalate",
      description:
        "Recovery Agent compares post-action telemetry against the twin prediction. Mismatches trigger rollback & replan; unresolved conflicts or budget exhaustion escalate to a human operator.",
      outputs: [
        `Final status: ${result?.escalated ? `ESCALATED (${result.escalation_reason})` : "RESTORED & STABLE"}`,
        `Restored load: ${result ? `${(result.restored_load_fraction * 100).toFixed(1)}%` : "—"}`,
        `Time to 90%: ${result ? `${result.time_to_90_s.toFixed(1)}s` : "—"}`,
      ],
    },
  ];

  const maxStep = stages.length - 1;
  const activeStage = stages[currentStep];
  const style = actorStyle(activeStage.actor);

  useEffect(() => {
    if (!autoPlay) return;
    const id = window.setInterval(() => {
      setCurrentStep((curr) => {
        if (curr >= maxStep) {
          setAutoPlay(false);
          return maxStep;
        }
        return curr + 1;
      });
    }, 1800);
    return () => window.clearInterval(id);
  }, [autoPlay, maxStep]);

  const handleNext = () => {
    setAutoPlay(false);
    setCurrentStep((c) => Math.min(maxStep, c + 1));
  };

  const handleOpenIn3D = () => {
    if (!ep) return;
    const totalFrames = ep.frames.frames.length;
    const mappedFrame = Math.min(
      Math.max(0, totalFrames - 1),
      Math.round((currentStep / maxStep) * Math.max(0, totalFrames - 1)),
    );
    setFrameIndex(mappedFrame);
    if (activeStage.actor === "Digital Twin") setViewMode("twin_preview");
    else if (activeStage.actor === "Diagnostic Agent") setViewMode("agent_belief");
    else setViewMode("ground_truth");
    setActiveTab("live-grid");
  };

  return (
    <div className="space-y-5 animate-fade-in-up">
      {/* Hero control bar */}
      <div className="glass-panel flex flex-wrap items-center justify-between gap-4 p-5">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-300">
            <Sparkles className="h-3.5 w-3.5" /> Interactive Two-Agent Workflow Demo
          </div>
          <h2 className="mt-1 text-xl font-bold text-white">
            Step-by-Step Fault Detection &amp; Recovery Orchestration
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Click <strong>Next Step</strong> to trigger each action across the{" "}
            <span className="text-amber-300">Diagnostic Agent</span>,{" "}
            <span className="text-emerald-300">Digital Twin</span>, and{" "}
            <span className="text-cyan-300">Recovery Agent</span>.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => {
              setAutoPlay(false);
              setCurrentStep(0);
            }}
            className="rounded-xl border border-slate-700 bg-slate-800/80 p-2.5 text-slate-200 transition hover:border-cyan-400"
            title="Reset workflow"
          >
            <RotateCcw className="h-4 w-4" />
          </button>
          <button
            onClick={() => {
              setAutoPlay(false);
              setCurrentStep((c) => Math.max(0, c - 1));
            }}
            disabled={currentStep === 0}
            className="flex items-center gap-1 rounded-xl border border-slate-700 bg-slate-800/80 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-cyan-400 disabled:opacity-40"
          >
            <ChevronLeft className="h-4 w-4" /> Prev
          </button>
          <button
            onClick={() => setAutoPlay((p) => !p)}
            className="flex items-center gap-1.5 rounded-xl border border-cyan-500/40 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25"
          >
            {autoPlay ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
            {autoPlay ? "Pause Auto" : "Auto-Play"}
          </button>
          <button
            onClick={handleNext}
            disabled={currentStep >= maxStep}
            className={`flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-cyan-400 to-sky-500 px-5 py-2 text-sm font-bold text-slate-950 shadow-lg shadow-cyan-500/25 transition hover:brightness-110 disabled:opacity-40 ${
              currentStep < maxStep && !autoPlay ? "animate-soft-pulse" : ""
            }`}
          >
            Next Step <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Progress rail */}
      <div className="glass-panel p-4">
        <div className="mb-3 flex items-center justify-between text-xs text-slate-400">
          <span>
            Step <strong className="text-white">{currentStep + 1}</strong> of {stages.length}
          </span>
          <span className="font-mono text-cyan-300">
            {Math.round(((currentStep + 1) / stages.length) * 100)}% complete
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
          {stages.map((st, idx) => {
            const done = idx < currentStep;
            const active = idx === currentStep;
            const stStyle = actorStyle(st.actor);
            return (
              <button
                key={st.id}
                onClick={() => {
                  setAutoPlay(false);
                  setCurrentStep(idx);
                }}
                className={`rounded-xl border p-2.5 text-left transition ${
                  active
                    ? `${stStyle.border} ${stStyle.glow} scale-[1.02] shadow-lg`
                    : done
                      ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-200"
                      : "border-slate-800 bg-slate-950/50 text-slate-500 hover:border-slate-600"
                }`}
              >
                <div className="flex items-center justify-between text-[10px] font-bold">
                  <span>STEP {st.id}</span>
                  {done && <span className="text-emerald-400">✓</span>}
                </div>
                <div className="mt-1 line-clamp-2 text-[11px] font-medium leading-tight text-slate-100">
                  {st.title}
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Active step spotlight + two-agent lane view */}
      <div className="grid gap-5 lg:grid-cols-3">
        <div
          key={activeStage.id}
          className={`glass-panel animate-fade-in-up border ${style.border} p-6 lg:col-span-2`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${style.badge}`}
            >
              {activeStage.actor === "Plant" ? (
                <Zap className="h-3.5 w-3.5" />
              ) : activeStage.actor === "Digital Twin" ? (
                <ShieldCheck className="h-3.5 w-3.5" />
              ) : (
                <Bot className="h-3.5 w-3.5" />
              )}
              {activeStage.actor}
            </span>
            <span className="rounded bg-slate-800/80 px-2.5 py-1 font-mono text-[11px] text-slate-300">
              {activeStage.nodeHint}
            </span>
          </div>

          <h3 className="mt-4 text-2xl font-bold text-white">
            {activeStage.id}. {activeStage.title}
          </h3>
          <p className="mt-2 text-sm leading-relaxed text-slate-300">{activeStage.description}</p>

          <div className="mt-5 grid gap-3 sm:grid-cols-3">
            {activeStage.outputs.map((out, i) => (
              <div key={i} className="glass-card p-3">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  Output {i + 1}
                </div>
                <div className="mt-1 font-mono text-xs text-slate-100">{out}</div>
              </div>
            ))}
          </div>

          <div className="mt-6 flex flex-wrap gap-3">
            <button
              onClick={handleOpenIn3D}
              className="flex items-center gap-1.5 rounded-xl bg-slate-800 px-4 py-2 text-xs font-semibold text-cyan-300 ring-1 ring-cyan-500/40 transition hover:bg-cyan-500/20"
            >
              <Activity className="h-4 w-4" /> View This Step in 3D Twin
            </button>
            <button
              onClick={() => setActiveTab("report")}
              className="flex items-center gap-1.5 rounded-xl bg-slate-800 px-4 py-2 text-xs font-semibold text-emerald-300 ring-1 ring-emerald-500/40 transition hover:bg-emerald-500/20"
            >
              Open Full Recovery Report →
            </button>
          </div>
        </div>

        {/* Two AI agents status sidebar */}
        <div className="space-y-4">
          <div
            className={`glass-panel border p-4 transition ${
              activeStage.actor === "Diagnostic Agent"
                ? "border-amber-400/70 bg-amber-500/10"
                : "border-slate-800"
            }`}
          >
            <div className="flex items-center gap-2 text-sm font-bold text-amber-300">
              <Bot className="h-4 w-4" /> Agent 1: Diagnostic Agent
            </div>
            <p className="mt-1.5 text-xs text-slate-300">
              Filters unreliable sensor telemetry using WLS + LNR bad-data screening, detects
              rule conflicts, and localizes the fault with confidence scores.
            </p>
            <div className="mt-2 font-mono text-[11px] text-amber-200/80">
              Status:{" "}
              {currentStep < 1
                ? "Standby"
                : currentStep <= 2
                  ? "ACTIVE — Analyzing telemetry"
                  : "Complete — Report handed off"}
            </div>
          </div>

          <div
            className={`glass-panel border p-4 transition ${
              activeStage.actor === "Recovery Agent" || activeStage.actor === "Digital Twin"
                ? "border-cyan-400/70 bg-cyan-500/10"
                : "border-slate-800"
            }`}
          >
            <div className="flex items-center gap-2 text-sm font-bold text-cyan-300">
              <ShieldCheck className="h-4 w-4" /> Agent 2: Recovery Agent
            </div>
            <p className="mt-1.5 text-xs text-slate-300">
              Assesses available DER energy &amp; load priorities, proposes ordered switching and
              dispatch plans, verifies them in the perturbed digital twin, saves checkpoints, and
              executes or escalates safely.
            </p>
            <div className="mt-2 font-mono text-[11px] text-cyan-200/80">
              Status:{" "}
              {currentStep < 3
                ? "Waiting for diagnosis"
                : currentStep < maxStep
                  ? "ACTIVE — Planning & verifying"
                  : result?.escalated
                    ? "Escalated to human operator"
                    : "Complete — Microgrid restored"}
            </div>
          </div>

          {/* Action log */}
          <div className="glass-panel max-h-[210px] overflow-y-auto p-4">
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Triggered Actions Log
            </div>
            <div className="space-y-1.5 text-xs">
              {stages.slice(0, currentStep + 1).map((st) => (
                <div
                  key={st.id}
                  className="flex items-center justify-between rounded-lg bg-slate-950/60 px-2.5 py-1.5"
                >
                  <span className="truncate text-slate-200">
                    {st.id}. {st.title}
                  </span>
                  <span className="ml-2 shrink-0 text-[10px] text-slate-400">{st.actor}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
