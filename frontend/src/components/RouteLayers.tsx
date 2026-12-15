import L from "leaflet";
import { memo, useMemo } from "react";
import { CircleMarker, Marker, Polyline, Popup, Tooltip } from "react-leaflet";
import { formatDateTime, formatDuration, formatMiles, formatRate, formatTime, formatWind } from "../lib/format";
import { ROUTE_COLORS, levelColor, levelInk, levelLabel } from "../lib/risk";
import { useTimeZone } from "../lib/timezone";
import type { Checkpoint, PlanResponse, RouteOption } from "../types";
import RiskChip from "./RiskChip";

interface Props {
  plan: PlanResponse;
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function CheckpointDetails({ route, cp }: { route: RouteOption; cp: Checkpoint }) {
  const tz = useTimeZone();
  const w = cp.weather;
  return (
    <div className="cp-popup">
      <div className="cp-popup-head">
        <b>
          {route.name} · mile {Math.round(cp.mile)}
        </b>
        <RiskChip level={cp.risk.level} small />
      </div>
      <div>ETA {formatDateTime(cp.eta, tz)}</div>
      {w ? (
        <ul>
          {cp.risk.factors.map((f) => (
            <li key={f.name} className={cp.risk.drivers.includes(f.name) ? "driver" : undefined}>
              <span className="dot" style={{ background: levelColor(f.level) }} />
              {f.name === "wind" && `Wind ${formatWind(w.wind_mph, w.gust_mph)} mph`}
              {f.name === "rain" && `Rain ${formatRate(w.rain_in_hr)} in/hr`}
              {f.name === "snow" && `Snow ${formatRate(w.snow_in_hr)} in/hr`}
              <span className="muted"> · {f.label}</span>
              {f.note && <div className="note">{f.note}</div>}
            </li>
          ))}
        </ul>
      ) : (
        <div className="muted">No forecast for this time.</div>
      )}
      {w?.temperature_f != null && <div className="muted">{Math.round(w.temperature_f)}°F</div>}
      <div className="muted small">
        Covers miles {Math.round(cp.segment_start_mile)}–{Math.round(cp.segment_end_mile)}
      </div>
    </div>
  );
}

// Worded pins, so the start is never mistaken for Route A's letter.
const pinIcon = (cls: string, text: string) =>
  L.divIcon({ className: `pin ${cls}`, html: `<span>${text}</span>`, iconSize: [46, 22], iconAnchor: [23, 11] });
const ORIGIN_ICON = pinIcon("origin", "Start");
const DEST_ICON = pinIcon("dest", "End");
const REST_ICON = L.divIcon({
  className: "stop rest",
  html: "<span>10h</span>",
  iconSize: [30, 18],
  iconAnchor: [15, 9],
});
const BREAK_ICON = L.divIcon({
  className: "stop break",
  html: "<span>30m</span>",
  iconSize: [30, 18],
  iconAnchor: [15, 9],
});

function RouteLine({
  route,
  selected,
  onSelect,
}: {
  route: RouteOption;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  const tz = useTimeZone();
  const color = ROUTE_COLORS[route.id];
  const handlers = useMemo(() => ({ click: () => onSelect(route.id) }), [onSelect, route.id]);
  const s = route.risk_summary;
  const label = (
    <Tooltip permanent direction="center" className={`route-label${selected ? " sel" : ""}`} interactive>
      <b style={{ color }}>{route.id}</b> {formatMiles(route.distance_miles)} · {formatDuration(route.duration_s)} ·{" "}
      <span style={{ color: levelInk(s.max_level) }}>{s.max_label}</span>
      {route.recommended ? " ★" : ""}
    </Tooltip>
  );

  if (!selected) {
    return (
      <>
        <Polyline
          positions={route.geometry}
          pathOptions={{ color: "#ffffff", weight: 7, opacity: 0.7 }}
          eventHandlers={handlers}
        />
        <Polyline positions={route.geometry} pathOptions={{ color, weight: 4, opacity: 0.75 }} eventHandlers={handlers}>
          {label}
        </Polyline>
        {route.checkpoints.map((cp) => (
          <CircleMarker
            key={cp.index}
            center={[cp.lat, cp.lon]}
            radius={2.5}
            pathOptions={{ color: "#fff", weight: 1, fillColor: levelColor(cp.risk.level), fillOpacity: 0.9 }}
            eventHandlers={handlers}
          >
            <Tooltip direction="top" offset={[0, -4]}>
              {route.id} · mile {Math.round(cp.mile)} · {formatTime(cp.eta, tz)} · {levelLabel(cp.risk.level)}
            </Tooltip>
          </CircleMarker>
        ))}
      </>
    );
  }

  return (
    <>
      <Polyline positions={route.geometry} pathOptions={{ color: "#0b1f2a", weight: 11, opacity: 0.85 }} />
      <Polyline positions={route.geometry} pathOptions={{ color: "#ffffff", weight: 8, opacity: 1 }}>
        {label}
      </Polyline>
      {route.checkpoints.map((cp) => (
        <Polyline
          key={`seg-${cp.index}`}
          positions={cp.path}
          pathOptions={{ color: levelColor(cp.risk.level), weight: 5.5, opacity: 1, lineCap: "butt" }}
        />
      ))}
      {route.rest_stops.map((r, i) => (
        <Marker key={`stop-${i}`} position={[r.lat, r.lon]} icon={r.kind === "rest" ? REST_ICON : BREAK_ICON}>
          <Tooltip direction="top" offset={[0, -8]}>
            {r.kind === "rest" ? "10-hour rest" : "30-minute break"} at mile {Math.round(r.mile)} · starts{" "}
            {formatDateTime(r.start, tz)}
          </Tooltip>
        </Marker>
      ))}
      {route.checkpoints.map((cp) => (
        <CircleMarker
          key={cp.index}
          center={[cp.lat, cp.lon]}
          // Small dots so the coloured road between them stays visible; a
          // checkpoint above Low is drawn a little larger so it stands out.
          radius={cp.risk.level ? 4.5 : 3}
          pathOptions={{ color: "#0b1f2a", weight: 1, fillColor: levelColor(cp.risk.level), fillOpacity: 1 }}
        >
          <Tooltip direction="top" offset={[0, -6]}>
            Mile {Math.round(cp.mile)} · {formatTime(cp.eta, tz)} · {levelLabel(cp.risk.level)}
          </Tooltip>
          <Popup>
            <CheckpointDetails route={route} cp={cp} />
          </Popup>
        </CircleMarker>
      ))}
    </>
  );
}

/** All routes, checkpoints, rest stops and summary labels. Doesn't depend on
 * the forecast slider, so scrubbing never re-renders these layers. */
function RouteLayers({ plan, selectedId, onSelect }: Props) {
  const ordered = [...plan.routes].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId));
  return (
    <>
      {ordered.map((r) => (
        <RouteLine
          key={`${r.id}-${r.id === selectedId}`}
          route={r}
          selected={r.id === selectedId}
          onSelect={onSelect}
        />
      ))}
      <Marker position={[plan.origin.lat, plan.origin.lon]} icon={ORIGIN_ICON}>
        <Tooltip direction="top" offset={[0, -10]}>
          Start: {plan.origin.label}
        </Tooltip>
      </Marker>
      <Marker position={[plan.destination.lat, plan.destination.lon]} icon={DEST_ICON}>
        <Tooltip direction="top" offset={[0, -10]}>
          End: {plan.destination.label}
        </Tooltip>
      </Marker>
    </>
  );
}

export default memo(RouteLayers);
