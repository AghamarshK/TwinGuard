import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  BookOpen,
  ClipboardCheck,
  FlaskConical,
  GitCompare,
  Layers,
  ListTree,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import { fetchLibrary } from "./lib/api";
import { useDemoStore, type TabId } from "./store/useDemoStore";
import { AgentTraceTab } from "./tabs/AgentTraceTab";
import { CompareTab } from "./tabs/CompareTab";
import { DocsTab } from "./tabs/DocsTab";
import { ExperimentsTab } from "./tabs/ExperimentsTab";
import { FaultLabTab } from "./tabs/FaultLabTab";
import { LiveGridTab } from "./tabs/LiveGridTab";
import { OverviewTab } from "./tabs/OverviewTab";
import { RecoveryReportTab } from "./tabs/RecoveryReportTab";
import { VerifierTab } from "./tabs/VerifierTab";
import { WorkflowTab } from "./tabs/WorkflowTab";

const TABS: { id: TabId; label: string; icon: typeof Layers }[] = [
  { id: "overview", label: "Overview", icon: Layers },
  { id: "workflow", label: "Workflow Demo", icon: Workflow },
  { id: "live-grid", label: "Live Grid (3D)", icon: Activity },
  { id: "report", label: "Recovery Report", icon: ClipboardCheck },
  { id: "agent-trace", label: "Agent Trace", icon: ListTree },
  { id: "compare", label: "Compare", icon: GitCompare },
  { id: "verifier", label: "Verifier", icon: ShieldCheck },
  { id: "experiments", label: "Experiments", icon: BarChart3 },
  { id: "fault-lab", label: "Fault Lab", icon: FlaskConical },
  { id: "docs", label: "Docs & Repro", icon: BookOpen },
];

export function App() {
  const { activeTab, setActiveTab, selectedEpisodeId, setSelectedEpisodeId } = useDemoStore();
  const libQuery = useQuery({ queryKey: ["library"], queryFn: fetchLibrary });

  useEffect(() => {
    if (!selectedEpisodeId && libQuery.data?.episodes.length) {
      const preferred =
        libQuery.data.episodes.find((e) => e.highlight_tags.includes("b5_caught_unsafe")) ??
        libQuery.data.episodes[0];
      setSelectedEpisodeId(preferred.episode_id);
    }
  }, [selectedEpisodeId, libQuery.data, setSelectedEpisodeId]);

  return (
    <div className="min-h-screen text-slate-100">
      <header className="sticky top-0 z-20 border-b border-slate-800/80 bg-[#050a14]/85 shadow-lg shadow-black/25 backdrop-blur-xl">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-sky-600 text-sm font-black text-slate-950 shadow-lg shadow-cyan-500/25">
              TG
            </div>
            <div>
              <div className="flex items-center gap-2 text-sm font-bold leading-tight text-white">
                TwinGuard
                <span className="hidden rounded-full border border-emerald-400/30 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium text-emerald-300 sm:inline">
                  2-Agent Recovery
                </span>
              </div>
              <div className="text-[11px] text-amber-300/90">simulation, quasi-static plant</div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="hidden text-xs text-slate-400 sm:inline">Active Episode:</span>
            <select
              value={selectedEpisodeId ?? ""}
              onChange={(e) => setSelectedEpisodeId(e.target.value)}
              className="max-w-[320px] truncate rounded-xl border border-slate-700/80 bg-slate-900/90 px-3 py-1.5 text-xs text-slate-200 transition focus:border-cyan-400 focus:outline-none"
            >
              {(libQuery.data?.episodes ?? []).map((ep) => (
                <option key={ep.episode_id} value={ep.episode_id}>
                  {ep.title}
                </option>
              ))}
            </select>
          </div>
        </div>

        <nav className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4 pb-2.5">
          {TABS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                onClick={() => setActiveTab(id)}
                className={`flex shrink-0 items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-medium transition-all ${
                  active
                    ? "bg-gradient-to-r from-cyan-500/25 to-sky-500/20 text-cyan-200 shadow-inner ring-1 ring-cyan-400/60"
                    : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            );
          })}
        </nav>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6">
        {activeTab === "overview" && <OverviewTab />}
        {activeTab === "workflow" && <WorkflowTab />}
        {activeTab === "live-grid" && <LiveGridTab />}
        {activeTab === "report" && <RecoveryReportTab />}
        {activeTab === "agent-trace" && <AgentTraceTab />}
        {activeTab === "compare" && <CompareTab />}
        {activeTab === "verifier" && <VerifierTab />}
        {activeTab === "experiments" && <ExperimentsTab />}
        {activeTab === "fault-lab" && <FaultLabTab />}
        {activeTab === "docs" && <DocsTab />}
      </main>
    </div>
  );
}
export default App;
