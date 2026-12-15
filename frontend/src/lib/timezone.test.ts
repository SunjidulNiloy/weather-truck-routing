import { describe, expect, it } from "vitest";
import { originPlaceName } from "./timezone";

describe("originPlaceName", () => {
  it("names the origin's own city, not the city in the zone id", () => {
    expect(originPlaceName("Dallas, Texas, United States", "America/Chicago")).toBe("Dallas");
    expect(originPlaceName("Chicago, IL", "America/Chicago")).toBe("Chicago");
  });

  it("falls back to the zone's name when the label has no city", () => {
    expect(originPlaceName("32.78, -96.80", "America/Chicago")).toMatch(/Central|America\/Chicago/);
    expect(originPlaceName(undefined, "America/Denver")).toMatch(/Mountain|America\/Denver/);
  });
});
