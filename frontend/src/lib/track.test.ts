import { describe, expect, it } from "vitest";
import { positionAt } from "./track";

const track: [number, number, number][] = [
  [0, 40, -100],
  [3600, 40, -99],
  [3600 * 2, 40, -99], // stopped for an hour
  [3600 * 3, 40, -98],
];

describe("positionAt", () => {
  it("interpolates while moving", () => {
    expect(positionAt(track, 1800)).toEqual([40, -99.5]);
  });
  it("holds still during a rest", () => {
    expect(positionAt(track, 5400)).toEqual([40, -99]);
  });
  it("is null before departure and parked after arrival", () => {
    expect(positionAt(track, -1)).toBeNull();
    expect(positionAt(track, 99999)).toEqual([40, -98]);
  });
});
