import { useEffect, useRef, useState } from "react";
import { SCALES, cssColor, rampColor } from "../lib/heatmap";
import { formatDateTime } from "../lib/format";
import { useTimeZone } from "../lib/timezone";
import { LEVELS, levelColor } from "../lib/risk";
import type { HeatVariable, HeatmapResponse, RouteOption } from "../types";

interface Props {
  heat: HeatmapResponse | null;
  loading: boolean;
  error: string | null;
  departure: string;
  hour: number;
  onHour: (h: number) => void;
  variable: HeatVariable;
  onVariable: (v: HeatVariable) => void;
  visible: boolean;
  onVisible: (v: boolean) => void;
  selected: RouteOption | null;
  onRetry: () => void;
}

const VARIABLES: { key: HeatVariable; label: string }[] = [
  { key: "risk", label: "Risk" },
  { key: "wind_mph", label: "Wind" },
  { key: "rain_in_hr", label: "Rain" },
  { key: "snow_in_hr", label: "Snow" },
];
const MAX_H = 48;
const PLAY_HOURS_PER_SECOND = 4;

function Legend({ variable }: { variable: HeatVariable }) {
  if (variable === "risk") {
    return (
      <div className="legend">
        {LEVELS.map((l) => (
          <span key={l.key}>
            <i style={{ background: l.color }} />
            {l.label}
          </span>
        ))}
      </div>
    );
  }
  const { stops, unit } = SCALES[variable];
  const max = stops[stops.length - 1][0];
  const gradient = Array.from({ length: 11 }, (_, i) => {
    const v = (max * i) / 10;
    const c = rampColor(stops, v);
    return `${cssColor([c[0], c[1], c[2], Math.max(c[3], 0.15)])} ${i * 10}%`;
  }).join(", ");
  return (
    <div className="legend ramp">
      <div className="ramp-bar" style={{ background: `linear-gradient(90deg, ${gradient})` }} />
      <div className="ramp-ticks">
        {stops.slice(1).map(([v]) => (
          <span key={v} style={{ left: `${(v / max) * 100}%` }}>
            {v}
          </span>
        ))}
        <em>{unit}</em>
      </div>
    </div>
  );
}

export default function ForecastPanel(p: Props) {
  const tz = useTimeZone();
  const [playing, setPlaying] = useState(false);
  const hourRef = useRef(p.hour);
  hourRef.current = p.hour;
  const { onHour } = p;

  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    let raf = requestAnimationFrame(function tick(now) {
      const next = hourRef.current + ((now - last) / 1000) * PLAY_HOURS_PER_SECOND;
      last = now;
      if (next >= MAX_H) {
        onHour(MAX_H);
        setPlaying(false);
        return;
      }
      onHour(next);
      raf = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(raf);
  }, [playing, onHour]);

  const at = new Date(new Date(p.departure).getTime() + p.hour * 3600_000);
  const ticks = p.selected?.checkpoints.filter((c) => c.elapsed_s <= MAX_H * 3600) ?? [];

  if (p.error && !p.heat) {
    // Without data, a slider and legend would suggest there is something to see.
    return (
      <div className="forecast-panel fp-error" role="status" aria-label="Corridor weather forecast">
        <p>The corridor heatmap couldn't load. {p.error} The routes and checkpoint weather are not affected.</p>
        <button type="button" className="retry" onClick={p.onRetry}>
          Try again
        </button>
      </div>
    );
  }

  return (
    <div className="forecast-panel" role="group" aria-label="Corridor weather forecast">
      <div className="fp-top">
        <button
          type="button"
          className="play"
          disabled={!p.heat}
          aria-label={playing ? "Pause" : "Play forecast"}
          onClick={() => {
            if (!playing && p.hour >= MAX_H) onHour(0);
            setPlaying(!playing);
          }}
        >
          {playing ? "❚❚" : "▶"}
        </button>
        <div className="fp-time">
          <strong>{formatDateTime(at, tz)}</strong>
          <span>departure +{Math.floor(p.hour)} h</span>
        </div>
        <div className="segmented small" role="radiogroup" aria-label="Heatmap layer">
          {VARIABLES.map((v) => (
            <button
              type="button"
              key={v.key}
              role="radio"
              aria-checked={p.variable === v.key}
              className={p.variable === v.key ? "on" : undefined}
              onClick={() => p.onVariable(v.key)}
            >
              {v.label}
            </button>
          ))}
        </div>
        <label className="check small">
          <input type="checkbox" checked={p.visible} onChange={(e) => p.onVisible(e.target.checked)} />
          Heatmap
        </label>
      </div>

      <div className="slider-wrap">
        <input
          type="range"
          min={0}
          max={MAX_H}
          step={0.25}
          value={p.hour}
          aria-label="Hours after departure"
          aria-valuetext={`${Math.floor(p.hour)} hours after departure, ${formatDateTime(at, tz)}`}
          onChange={(e) => {
            setPlaying(false);
            onHour(Number(e.target.value));
          }}
        />
        <div className="cp-ticks" aria-hidden>
          {ticks.map((c) => (
            <i
              key={c.index}
              style={{ left: `${(c.elapsed_s / (MAX_H * 3600)) * 100}%`, background: levelColor(c.risk.level) }}
              title={`Mile ${Math.round(c.mile)}`}
            />
          ))}
        </div>
        <div className="hour-scale" aria-hidden>
          {[0, 12, 24, 36, 48].map((h) => (
            <span key={h} style={{ left: `${(h / MAX_H) * 100}%` }}>
              {h}h
            </span>
          ))}
        </div>
      </div>

      <div className="fp-bottom">
        <Legend variable={p.variable} />
        <span className="fp-status">
          {p.loading && (
            <>
              <span className="spinner dark" aria-hidden /> Loading corridor forecast…
            </>
          )}
          {p.error && <span className="error-text">{p.error}</span>}
          {p.heat && !p.loading && !p.error && (
            <>
              ~{Math.round(p.heat.grid.cell_miles)} mi grid · ticks show {p.selected?.name ?? "route"} checkpoints
            </>
          )}
        </span>
      </div>
    </div>
  );
}
