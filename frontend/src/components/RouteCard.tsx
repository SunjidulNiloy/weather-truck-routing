import { memo } from "react";
import { formatDateTime, formatDuration, formatMiles } from "../lib/format";
import { ROUTE_COLORS } from "../lib/risk";
import type { Checkpoint, RouteOption } from "../types";
import CheckpointTable from "./CheckpointTable";
import RiskBar from "./RiskBar";
import RiskChip from "./RiskChip";

interface Props {
  route: RouteOption;
  selected: boolean;
  onSelect: (id: string) => void;
  onPickCheckpoint: (routeId: string, cp: Checkpoint) => void;
}

function RouteCard({ route, selected, onSelect, onPickCheckpoint }: Props) {
  const s = route.risk_summary;
  const breaks = route.duration_s - route.drive_duration_s;
  return (
    <article className={`route-card${selected ? " selected" : ""}${route.recommended ? " recommended" : ""}`}>
      <button type="button" className="route-head" onClick={() => onSelect(route.id)} aria-expanded={selected}>
        <span className="route-badge" style={{ background: ROUTE_COLORS[route.id] }}>
          {route.id}
        </span>
        <span className="route-title">
          <strong>{route.name}</strong>
          {route.recommended && <span className="rec-tag">Recommended</span>}
          <small>{route.via || "Main roads"}</small>
        </span>
        <RiskChip level={s.max_level} />
      </button>

      <dl className="route-stats">
        <div>
          <dt>Distance</dt>
          <dd>{formatMiles(route.distance_miles)}</dd>
        </div>
        <div>
          <dt>Travel time</dt>
          <dd title={breaks > 0 ? `${formatDuration(route.drive_duration_s)} driving + ${formatDuration(breaks)} rest` : undefined}>
            {formatDuration(route.duration_s)}
          </dd>
        </div>
        <div>
          <dt>Arrives</dt>
          <dd>{formatDateTime(route.arrival)}</dd>
        </div>
      </dl>

      <RiskBar summary={s} total={route.distance_miles} />
      <p className="risk-line">
        <span>
          Severe+ <b>{Math.round(s.miles_by_level.severe + s.miles_by_level.no_travel)} mi</b>
        </span>
        <span>
          High <b>{Math.round(s.miles_by_level.high)} mi</b>
        </span>
        <span title="Mile-weighted average on a 0 (Low) to 4 (No Travel) scale">
          Avg risk <b>{s.average_risk.toFixed(2)}</b>
        </span>
      </p>

      {selected && (
        <>
          {route.rest_stops.length > 0 && (
            <p className="muted small">
              Includes {route.rest_stops.filter((r) => r.kind === "rest").length} overnight rest and{" "}
              {route.rest_stops.filter((r) => r.kind === "break").length} short break
              {route.rest_stops.filter((r) => r.kind === "break").length === 1 ? "" : "s"} ({formatDuration(breaks)}).
            </p>
          )}
          <CheckpointTable checkpoints={route.checkpoints} onPick={(cp) => onPickCheckpoint(route.id, cp)} />
        </>
      )}
    </article>
  );
}

export default memo(RouteCard);
