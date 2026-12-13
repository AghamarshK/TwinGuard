import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import { fetchDocMarkdown } from "../lib/api";

const DOCS = [
  ["results", "Results"],
  ["readme", "README"],
  ["phase_log", "Phase Log"],
  ["decisions", "Decisions"],
  ["topologies", "Topologies"],
] as const;

export function DocsTab() {
  const [docName, setDocName] = useState<(typeof DOCS)[number][0]>("results");
  const query = useQuery({
    queryKey: ["doc", docName],
    queryFn: () => fetchDocMarkdown(docName),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 rounded-xl border border-slate-800 bg-[#0f172a] p-3">
        {DOCS.map(([key, label]) => (
          <button
            key={key}
            onClick={() => setDocName(key)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              docName === key
                ? "bg-cyan-500 text-slate-950"
                : "border border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="prose prose-invert max-w-none rounded-xl border border-slate-800 bg-[#0f172a] p-6 text-sm text-slate-200">
        <ReactMarkdown>{query.data ?? "Loading document…"}</ReactMarkdown>
      </div>
    </div>
  );
}
