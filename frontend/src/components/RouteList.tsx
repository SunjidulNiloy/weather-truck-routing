import { ROUTE_COLORS } from "../lib/risk";
import type { Checkpoint, PlanResponse } from "../types";
import RouteCard from "./RouteCard";

interface Props {
  plan: PlanResponse;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onPickCheckpoint: (routeId: string, cp: Checkpoint) => void;
}

export default function RouteList({ plan, selectedId, onSelect, onPickCheckpoint }: Props) {
  const rec = plan.recommendation;
  const best = plan.routes.find((r) => r.id === rec.route_id)!;
  const ordered = [...plan.routes].sort((a, b) => a.rank - b.rank);
  const danger = best.risk_summary.miles_by_level.no_travel > 0;
  const caution = !danger && best.risk_summary.miles_by_level.severe > 0;
  return (
    <section className="results" aria-live="polite">
      <div className={`rec-box${danger ? " danger" : caution ? " caution" : ""}`}>
        <h2>
          <span className="route-badge" style={{ background: ROUTE_COLORS[best.id] }}>
            {best.id}
          </span>
          {danger ? `${best.name} is the least risky, but no route is safe` : `${best.name} is the safest choice`}
        </h2>
        {rec.reasons.length > 0 && (
          <ul>
            {rec.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        )}
        {rec.warnings.map((w) => (
          <p key={w} className="warning">
            {w}
          </p>
        ))}
      </div>
      {plan.routes.length < 3 && (
        <p className="muted small">
          Only {plan.routes.length} distinct route{plan.routes.length === 1 ? "" : "s"} could be found between these
          places.
        </p>
      )}
      {ordered.map((r) => (
        <RouteCard
          key={r.id}
          route={r}
          destTz={plan.destination.tz}
          selected={r.id === selectedId}
          onSelect={onSelect}
          onPickCheckpoint={onPickCheckpoint}
        />
      ))}
    </section>
  );
}
