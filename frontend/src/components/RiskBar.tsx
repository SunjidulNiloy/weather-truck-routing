import { LEVELS, UNKNOWN_COLOR } from "../lib/risk";
import type { RiskSummary } from "../types";

/** Stacked bar of miles at each risk level. */
export default function RiskBar({ summary, total }: { summary: RiskSummary; total: number }) {
  const parts = [
    ...LEVELS.map((l) => ({ key: l.key, label: l.label, color: l.color, miles: summary.miles_by_level[l.key] })),
    { key: "unknown", label: "No forecast", color: UNKNOWN_COLOR, miles: summary.unknown_miles },
  ].filter((p) => p.miles > 0);
  const described = parts.map((p) => `${p.label} ${Math.round(p.miles)} mi`).join(", ");
  return (
    <div className="risk-bar" role="img" aria-label={`Miles by risk: ${described}`}>
      {parts.map((p) => (
        <span
          key={p.key}
          style={{ width: `${(p.miles / total) * 100}%`, background: p.color }}
          title={`${p.label}: ${Math.round(p.miles)} mi`}
        />
      ))}
    </div>
  );
}
