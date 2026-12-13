// TypeScript contracts mirroring src/twinguard/web/contracts.py & web/schemas/*.schema.json

export interface Vec3 {
  x: number;
  y: number;
  z: number;
}

export interface BusExport {
  bus_id: string;
  index: number;
  vn_kv: number;
  position: Vec3;
  is_main_grid: boolean;
  is_gfm_bus: boolean;
}

export interface LineExport {
  line_id: string;
  switch_id: string | null;
  from_bus: string;
  to_bus: string;
  is_tie: boolean;
  max_i_ka: number;
}

export interface DeviceExport {
  device_id: string;
  kind: "load" | "pv" | "battery";
  bus_id: string;
  rated_mw: number;
  priority: "critical" | "important" | "deferrable" | null;
}

export interface NetworkExport {
  network_kind: string;
  label: string;
  buses: BusExport[];
  lines: LineExport[];
  devices: DeviceExport[];
  limits: Record<string, number | boolean>;
}

export interface Violation {
  kind: string;
  element_id: string;
  value: number;
  limit: number;
}

export interface Conflict {
  kind: string;
  element_id: string;
  category: "resolved_by_reread" | "unresolved" | "suspected_bad_sensor";
  details: string;
}

export interface FrameSnapshot {
  frame_index: number;
  time_s: number;
  node: string;
  event_type: string;
  summary: string;
  fault_location: string | null;
  true_bus_voltages_pu: Record<string, number>;
  true_line_loading_pct: Record<string, number>;
  true_switch_states: Record<string, boolean>;
  true_battery_soc: number;
  true_battery_power_mw: number;
  true_pv_output_mw: Record<string, number>;
  true_unsupplied_loads: string[];
  true_islands: string[][];
  true_violations: Violation[];
  belief_bus_voltages_pu: Record<string, number>;
  belief_switch_states: Record<string, boolean>;
  suspected_bad_sensors: string[];
  conflicts: Conflict[];
  twin_predicted_voltages_pu: Record<string, number>;
  twin_passed: boolean | null;
  twin_violations: Violation[];
}

export interface EpisodeFramesExport {
  episode_id: string;
  label: string;
  fault_type: string;
  fault_target: string;
  fault_level: string;
  proposer: string;
  mismatch_scale: number;
  robust_k: number;
  frames: FrameSnapshot[];
}

export interface EpisodeResult {
  scenario_id: string;
  system_id: string;
  seed: number;
  restored_load_fraction: number;
  energy_not_served_mwh: number;
  time_to_90_s: number;
  unsafe_actions: number;
  infeasible_actions: number;
  rollbacks: number;
  escalated: boolean;
  escalation_reason: string | null;
  verifier_confusion: {
    true_positives: number;
    false_positives: number;
    true_negatives: number;
    false_negatives: number;
  };
  config_hash: string | null;
}

export interface TraceEvent {
  episode_id: string;
  time_s: number;
  node: string;
  event_type: string;
  payload: Record<string, unknown>;
}

export interface EpisodeBundleExport {
  result: EpisodeResult;
  frames: EpisodeFramesExport;
  trace: TraceEvent[];
}

export interface LibraryEntry {
  episode_id: string;
  title: string;
  pair_id: string;
  scenario_id: string;
  seed: number;
  system_id: string;
  fault_type: string;
  fault_target: string;
  fault_level: string;
  proposer: string;
  restored_load_fraction: number;
  time_to_90_s: number;
  unsafe_actions: number;
  infeasible_actions: number;
  rollbacks: number;
  escalated: boolean;
  config_hash: string;
  highlight_tags: string[];
}

export interface LibraryExport {
  label: string;
  episodes: LibraryEntry[];
}

export interface MetricCIExport {
  group: Record<string, string | number>;
  metric: string;
  mean: number;
  ci_low: number;
  ci_high: number;
  n_samples: number;
}

export interface ExperimentExport {
  rq_id: string;
  title: string;
  config_path: string;
  config_hash: string;
  seed_range: string;
  n_rows: number;
  label: string;
  metrics: MetricCIExport[];
}

export interface LiveRunRequest {
  seed: number;
  system_id: "B1" | "B2" | "B3" | "B4" | "B5";
  fault_type: "line_fault" | "breaker_failure" | "pv_trip" | "battery_derate" | "grid_loss";
  fault_level: "none" | "low" | "medium" | "high";
  proposer: "heuristic" | "noisy" | "llm";
  mismatch_scale: number;
  robust_k: number;
  operator_delay_s: number;
}
