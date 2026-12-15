import { describe, expect, it } from "vitest";
import type { HeatmapResponse } from "../types";
import { RISK_RGBA, SCALES, rampColor, renderFrame } from "./heatmap";

const heat: HeatmapResponse = {
  grid: { cols: 3, rows: 2, west: 0, east: 3, north: 2, south: 0, cell_miles: 10 },
  cells: [1, 4],
  times: ["t0", "t1"],
  layers: {
    risk: [
      [0, 3],
      [2, -1],
    ],
    wind_mph: [
      [10, 40],
      [30, null],
    ],
    rain_in_hr: [
      [0, 0.3],
      [0.1, 0.1],
    ],
    snow_in_hr: [
      [0, 0],
      [0, 0],
    ],
  },
};

describe("rampColor", () => {
  it("clamps below and above the scale", () => {
    const stops = SCALES.wind_mph.stops;
    expect(rampColor(stops, -5)).toEqual(stops[0][1]);
    expect(rampColor(stops, 99)).toEqual(stops[stops.length - 1][1]);
  });
  it("lands exactly on a stop", () => {
    expect(rampColor(SCALES.wind_mph.stops, 25)).toEqual([250, 204, 21, 0.5]);
  });
});

describe("renderFrame", () => {
  it("paints only corridor cells", () => {
    const px = renderFrame(heat, "risk", 0);
    expect(px.length).toBe(3 * 2 * 4);
    expect(px[0 * 4 + 3]).toBe(0); // cell 0 is outside the corridor
    expect(Array.from(px.slice(4 * 4, 4 * 4 + 3))).toEqual(RISK_RGBA[3].slice(0, 3));
  });
  it("interpolates continuous values between hours", () => {
    const half = renderFrame(heat, "wind_mph", 0.5); // cell 1: 10 -> 30 mph => 20 mph
    const at20 = rampColor(SCALES.wind_mph.stops, 20);
    expect(half[4 + 3]).toBe(Math.round(at20[3] * 255));
  });
  it("leaves missing forecasts transparent", () => {
    const px = renderFrame(heat, "risk", 1);
    expect(px[4 * 4 + 3]).toBe(0);
  });
});
