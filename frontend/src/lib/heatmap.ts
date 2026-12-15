import type { HeatVariable, HeatmapResponse } from "../types";

type RGBA = [number, number, number, number]; // alpha 0..1
type Stop = [number, RGBA];

/** Colour ramps. Stops sit on the risk table's thresholds so a colour means
 * the same thing on every layer: yellow = Moderate, orange = High, red =
 * Severe, near-black = No Travel. Calm weather fades to transparent. */
export const SCALES: Record<Exclude<HeatVariable, "risk">, { unit: string; stops: Stop[] }> = {
  wind_mph: {
    unit: "mph",
    stops: [
      [0, [56, 189, 248, 0]],
      [15, [56, 189, 248, 0.22]],
      [25, [250, 204, 21, 0.5]],
      [35, [251, 146, 60, 0.62]],
      [45, [239, 68, 68, 0.72]],
      [55, [17, 24, 39, 0.82]],
    ],
  },
  rain_in_hr: {
    unit: "in/hr",
    stops: [
      [0, [125, 211, 252, 0]],
      [0.02, [125, 211, 252, 0.28]],
      [0.1, [250, 204, 21, 0.5]],
      [0.25, [251, 146, 60, 0.62]],
      [0.5, [239, 68, 68, 0.72]],
      [1.0, [17, 24, 39, 0.82]],
    ],
  },
  snow_in_hr: {
    unit: "in/hr",
    stops: [
      [0, [191, 219, 254, 0]],
      [0.1, [191, 219, 254, 0.35]],
      [0.5, [250, 204, 21, 0.5]],
      [1.0, [251, 146, 60, 0.62]],
      [2.0, [239, 68, 68, 0.72]],
      [3.0, [17, 24, 39, 0.82]],
    ],
  },
};

export const RISK_RGBA: RGBA[] = [
  [34, 197, 94, 0.16],
  [250, 204, 21, 0.5],
  [251, 146, 60, 0.62],
  [239, 68, 68, 0.72],
  [17, 24, 39, 0.82],
];

const TRANSPARENT: RGBA = [0, 0, 0, 0];

export function rampColor(stops: Stop[], v: number): RGBA {
  if (v <= stops[0][0]) return stops[0][1];
  for (let i = 1; i < stops.length; i++) {
    const [x1, c1] = stops[i];
    if (v <= x1) {
      const [x0, c0] = stops[i - 1];
      const t = (v - x0) / (x1 - x0);
      return mix(c0, c1, t);
    }
  }
  return stops[stops.length - 1][1];
}

export function mix(a: RGBA, b: RGBA, t: number): RGBA {
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t, a[3] + (b[3] - a[3]) * t];
}

function cellColor(variable: HeatVariable, v: number | null): RGBA {
  if (v == null || v < 0) return TRANSPARENT;
  if (variable === "risk") return RISK_RGBA[v] ?? TRANSPARENT;
  return rampColor(SCALES[variable].stops, v);
}

/** Interpolated value between two hourly frames (null-safe). */
function blend(a: number | null, b: number | null, t: number): number | null {
  if (a == null || b == null) return t < 0.5 ? a : b;
  return a + (b - a) * t;
}

/**
 * RGBA pixels (one per grid cell, row-major from the top-left) for a
 * fractional hour. Continuous layers interpolate the weather values;
 * the categorical risk layer cross-fades colours, so scrubbing is smooth.
 */
export function renderFrame(heat: HeatmapResponse, variable: HeatVariable, hour: number): Uint8ClampedArray<ArrayBuffer> {
  const { cols, rows } = heat.grid;
  const out = new Uint8ClampedArray(cols * rows * 4);
  const frames = heat.layers[variable];
  const h = Math.max(0, Math.min(frames.length - 1, hour));
  const i0 = Math.floor(h);
  const i1 = Math.min(frames.length - 1, i0 + 1);
  const t = h - i0;
  const f0 = frames[i0];
  const f1 = frames[i1];
  for (let k = 0; k < heat.cells.length; k++) {
    let c: RGBA;
    if (variable === "risk") {
      c = mix(cellColor("risk", f0[k]), cellColor("risk", f1[k]), t);
    } else {
      c = cellColor(variable, blend(f0[k], f1[k], t));
    }
    const p = heat.cells[k] * 4;
    out[p] = c[0];
    out[p + 1] = c[1];
    out[p + 2] = c[2];
    out[p + 3] = Math.round(c[3] * 255);
  }
  return out;
}

export function cssColor(c: RGBA): string {
  return `rgba(${Math.round(c[0])}, ${Math.round(c[1])}, ${Math.round(c[2])}, ${c[3].toFixed(2)})`;
}
