import type {
  EpisodeBundleExport,
  EpisodeFramesExport,
  EpisodeResult,
  ExperimentExport,
  LibraryExport,
  LiveRunRequest,
  NetworkExport,
  TraceEvent,
} from "../types/contracts";

async function fetchJsonWithFallback<T>(apiUrl: string, staticUrl: string): Promise<T> {
  try {
    const resp = await fetch(apiUrl);
    if (resp.ok) {
      return (await resp.json()) as T;
    }
  } catch {
    // Fall back to bundled static JSON for offline mode.
  }
  const fallback = await fetch(staticUrl);
  if (!fallback.ok) {
    throw new Error(`Failed to load ${apiUrl} or ${staticUrl}`);
  }
  return (await fallback.json()) as T;
}

export function fetchNetwork(): Promise<NetworkExport> {
  return fetchJsonWithFallback<NetworkExport>("/api/network", "/data/network.json");
}

export function fetchLibrary(): Promise<LibraryExport> {
  return fetchJsonWithFallback<LibraryExport>("/api/library", "/data/library.json");
}

export function fetchExperiment(rqId: string): Promise<ExperimentExport> {
  return fetchJsonWithFallback<ExperimentExport>(
    `/api/experiments/${rqId}`,
    `/data/experiments/${rqId}.json`,
  );
}

export async function fetchEpisodeBundle(episodeId: string): Promise<EpisodeBundleExport> {
  try {
    const resp = await fetch(`/api/episodes/${episodeId}`);
    if (resp.ok) {
      return (await resp.json()) as EpisodeBundleExport;
    }
  } catch {
    // Fall back to static episode folder files.
  }
  const [result, frames, traceText] = await Promise.all([
    fetch(`/data/episodes/${episodeId}/result.json`).then((r) => r.json() as Promise<EpisodeResult>),
    fetch(`/data/episodes/${episodeId}/frames.json`).then(
      (r) => r.json() as Promise<EpisodeFramesExport>,
    ),
    fetch(`/data/episodes/${episodeId}/trace.jsonl`).then((r) => r.text()),
  ]);
  const trace: TraceEvent[] = traceText
    .trim()
    .split("\n")
    .filter(Boolean)
    .map((line) => JSON.parse(line) as TraceEvent);
  return { result, frames, trace };
}

export async function fetchDocMarkdown(name: string): Promise<string> {
  const resp = await fetch(`/api/docs/${name}`);
  if (!resp.ok) {
    return `# ${name}\n\nStart the FastAPI backend (\`uvicorn twinguard.web.api:app\`) to load live Markdown docs from disk.`;
  }
  return resp.text();
}

export async function startLiveRun(
  req: LiveRunRequest,
): Promise<{ run_id: string; status: string; ws_url: string }> {
  const resp = await fetch("/api/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!resp.ok) {
    throw new Error(`Live run failed with HTTP ${resp.status}`);
  }
  return (await resp.json()) as { run_id: string; status: string; ws_url: string };
}
