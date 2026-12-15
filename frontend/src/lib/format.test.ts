import { describe, expect, it } from "vitest";
import { formatDuration, formatRate, formatWind, nextFullHour } from "./format";

describe("format", () => {
  it("durations", () => {
    expect(formatDuration(45 * 60)).toBe("45 min");
    expect(formatDuration(2 * 3600 + 5 * 60)).toBe("2 h 05 min");
    expect(formatDuration(30 * 3600)).toBe("1 d 6 h");
  });
  it("wind shows gusts only when notably higher", () => {
    expect(formatWind(20, 21)).toBe("20");
    expect(formatWind(20, 35)).toBe("20 (g35)");
  });
  it("rates", () => {
    expect(formatRate(0)).toBe("0");
    expect(formatRate(0.004)).toBe("<0.01");
    expect(formatRate(0.256)).toBe("0.26");
  });
  it("next full hour", () => {
    const d = nextFullHour(new Date(2026, 0, 1, 10, 20));
    expect([d.getHours(), d.getMinutes()]).toEqual([11, 0]);
  });
});
