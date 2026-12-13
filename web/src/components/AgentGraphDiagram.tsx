interface NodePos {
  id: string;
  x: number;
  y: number;
  label: string;
}

const NODE_LAYOUT: NodePos[] = [
  { id: "Observe", x: 70, y: 70, label: "Observe" },
  { id: "Estimate", x: 195, y: 70, label: "Estimate" },
  { id: "Diagnose", x: 320, y: 70, label: "Diagnose" },
  { id: "Propose", x: 445, y: 70, label: "Propose" },
  { id: "Verify", x: 570, y: 70, label: "Verify" },
  { id: "Checkpoint", x: 695, y: 70, label: "Checkpoint" },
  { id: "Execute", x: 695, y: 170, label: "Execute" },
  { id: "Confirm", x: 570, y: 170, label: "Confirm" },
  { id: "Retry", x: 445, y: 170, label: "Retry" },
  { id: "Rollback", x: 320, y: 170, label: "Rollback" },
  { id: "Escalate", x: 195, y: 170, label: "Escalate" },
  { id: "Done", x: 70, y: 170, label: "Done" },
];

const EDGES: [string, string][] = [
  ["Observe", "Estimate"],
  ["Estimate", "Diagnose"],
  ["Diagnose", "Propose"],
  ["Propose", "Verify"],
  ["Verify", "Checkpoint"],
  ["Checkpoint", "Execute"],
  ["Execute", "Confirm"],
  ["Confirm", "Done"],
  ["Confirm", "Retry"],
  ["Confirm", "Rollback"],
  ["Retry", "Execute"],
  ["Rollback", "Propose"],
  ["Rollback", "Escalate"],
  ["Verify", "Propose"],
  ["Verify", "Escalate"],
  ["Estimate", "Escalate"],
  ["Diagnose", "Escalate"],
];

export function AgentGraphDiagram({
  visitCounts,
  activeNode,
  onSelectNode,
}: {
  visitCounts: Map<string, number>;
  activeNode: string | null;
  onSelectNode: (nodeId: string) => void;
}) {
  const posMap = new Map(NODE_LAYOUT.map((n) => [n.id, n]));

  return (
    <svg viewBox="0 0 770 235" className="h-[225px] w-full rounded-lg bg-[#050914]">
      <defs>
        <marker
          id="tg-arrow"
          viewBox="0 0 10 10"
          refX="9"
          refY="5"
          markerWidth="5"
          markerHeight="5"
          orient="auto-start-reverse"
        >
          <path d="M 0 0 L 10 5 L 0 10 z" fill="#475569" />
        </marker>
      </defs>

      {EDGES.map(([fromId, toId]) => {
        const a = posMap.get(fromId);
        const b = posMap.get(toId);
        if (!a || !b) return null;
        const bothVisited = (visitCounts.get(fromId) ?? 0) > 0 && (visitCounts.get(toId) ?? 0) > 0;
        return (
          <line
            key={`${fromId}-${toId}`}
            x1={a.x}
            y1={a.y}
            x2={b.x}
            y2={b.y}
            stroke={bothVisited ? "#22d3ee" : "#1e293b"}
            strokeWidth={bothVisited ? 2 : 1.2}
            strokeOpacity={bothVisited ? 0.65 : 0.7}
            markerEnd="url(#tg-arrow)"
          />
        );
      })}

      {NODE_LAYOUT.map((node) => {
        const count = visitCounts.get(node.id) ?? 0;
        const isActive = activeNode === node.id;
        const fill = isActive
          ? "#0891b2"
          : count > 0
            ? node.id === "Escalate"
              ? "#78350f"
              : node.id === "Rollback"
                ? "#881337"
                : "#0f2a3d"
            : "#0f172a";
        const stroke = isActive
          ? "#22d3ee"
          : count > 0
            ? node.id === "Escalate"
              ? "#fbbf24"
              : node.id === "Rollback"
                ? "#fb7185"
                : "#38bdf8"
            : "#334155";
        return (
          <g
            key={node.id}
            onClick={() => onSelectNode(node.id)}
            className="cursor-pointer transition"
          >
            <rect
              x={node.x - 46}
              y={node.y - 19}
              width={92}
              height={38}
              rx={8}
              fill={fill}
              stroke={stroke}
              strokeWidth={isActive ? 2.6 : 1.4}
            />
            <text
              x={node.x}
              y={node.y + 4}
              textAnchor="middle"
              fill={count > 0 || isActive ? "#f8fafc" : "#64748b"}
              fontSize="11"
              fontWeight={isActive ? "700" : "500"}
            >
              {node.label}
            </text>
            {count > 0 && (
              <g>
                <circle cx={node.x + 40} cy={node.y - 16} r={9} fill="#22d3ee" />
                <text
                  x={node.x + 40}
                  y={node.y - 12.5}
                  textAnchor="middle"
                  fill="#050914"
                  fontSize="9"
                  fontWeight="700"
                >
                  {count}
                </text>
              </g>
            )}
          </g>
        );
      })}
    </svg>
  );
}
