import { create } from "zustand";

export type TabId =
  | "overview"
  | "workflow"
  | "live-grid"
  | "report"
  | "agent-trace"
  | "compare"
  | "verifier"
  | "experiments"
  | "fault-lab"
  | "docs";

export type ViewMode = "ground_truth" | "agent_belief" | "twin_preview";

interface DemoState {
  activeTab: TabId;
  selectedEpisodeId: string | null;
  frameIndex: number;
  selectedTraceIndex: number;
  isPlaying: boolean;
  speed: number;
  viewMode: ViewMode;
  selectedElementId: string | null;
  setActiveTab: (tab: TabId) => void;
  setSelectedEpisodeId: (id: string | null) => void;
  setFrameIndex: (idx: number) => void;
  setSelectedTraceIndex: (idx: number) => void;
  stepFrame: (maxFrame: number) => void;
  setIsPlaying: (playing: boolean) => void;
  setSpeed: (speed: number) => void;
  setViewMode: (mode: ViewMode) => void;
  setSelectedElementId: (id: string | null) => void;
}

export const useDemoStore = create<DemoState>((set) => ({
  activeTab: "overview",
  selectedEpisodeId: null,
  frameIndex: 0,
  selectedTraceIndex: 0,
  isPlaying: false,
  speed: 1,
  viewMode: "ground_truth",
  selectedElementId: null,
  setActiveTab: (activeTab) => set({ activeTab }),
  setSelectedEpisodeId: (selectedEpisodeId) =>
    set({ selectedEpisodeId, frameIndex: 0, selectedTraceIndex: 0, isPlaying: false }),
  setFrameIndex: (frameIndex) => set({ frameIndex }),
  setSelectedTraceIndex: (selectedTraceIndex) => set({ selectedTraceIndex }),
  stepFrame: (maxFrame) =>
    set((state) => {
      if (state.frameIndex >= maxFrame) {
        return { isPlaying: false, frameIndex: maxFrame };
      }
      return { frameIndex: state.frameIndex + 1 };
    }),
  setIsPlaying: (isPlaying) => set({ isPlaying }),
  setSpeed: (speed) => set({ speed }),
  setViewMode: (viewMode) => set({ viewMode }),
  setSelectedElementId: (selectedElementId) => set({ selectedElementId }),
}));
