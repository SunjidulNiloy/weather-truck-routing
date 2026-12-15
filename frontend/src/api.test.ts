import { afterEach, describe, expect, it, vi } from "vitest";
import { api, BUSY_RETRY_MS } from "./api";

const needed = {
  url: "https://api.open-meteo.com/v1/forecast",
  params: {
    hourly: "wind_speed_10m",
    start_date: "2026-12-15",
    end_date: "2026-12-17",
  },
  cells: [
    [41.85, -87.6],
    [41.85, -88.0],
    [41.9, -88.4],
  ] as [number, number][],
  chunk_size: 2,
};

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => vi.unstubAllGlobals());

describe("weather fallback", () => {
  it("fetches the listed forecasts from Open-Meteo and resends the request with them", async () => {
    const calls: { url: string; body?: unknown }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        calls.push({
          url,
          body: init?.body ? JSON.parse(String(init.body)) : undefined,
        });
        if (url.startsWith("/api/plan")) {
          const sent = calls.filter((c) => c.url.startsWith("/api/plan")).length;
          return sent === 1 ? json({ error: "limited", weather_needed: needed }, 409) : json({ routes: [] });
        }
        const lats = new URL(url).searchParams.get("latitude")!.split(",");
        const items = lats.map((lat) => ({
          latitude: Number(lat),
          hourly: { time: [1] },
        }));
        return json(items.length === 1 ? items[0] : items);
      }),
    );

    const out = await api.plan({
      origin: { label: "Chicago, IL" },
      destination: { label: "Denver, CO" },
      departure_local: "2026-12-15T10:00",
      load_weight_lb: 35000,
      checkpoint_interval_miles: 25,
      hos_breaks: true,
    });

    expect(out).toEqual({ routes: [] });
    const meteo = calls.filter((c) => c.url.startsWith("https://api.open-meteo.com/"));
    expect(meteo).toHaveLength(2); // 3 cells in chunks of 2
    expect(new URL(meteo[0].url).searchParams.get("start_date")).toBe("2026-12-15");
    const resent = calls[calls.length - 1].body as {
      weather: { cells: unknown[]; data: unknown[] };
    };
    expect(resent.weather.cells).toHaveLength(3);
    expect(resent.weather.data).toHaveLength(3);
  });

  it("keeps earlier forecasts when the server asks for more cells a second time", async () => {
    const bodies: { weather?: { cells: unknown[] } }[] = [];
    const extra = { ...needed, cells: [[42.0, -89.0]] as [number, number][] };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.startsWith("/api/heatmap")) {
          bodies.push(JSON.parse(String(init?.body)));
          if (bodies.length === 1) return json({ error: "limited", weather_needed: needed }, 409);
          if (bodies.length === 2) return json({ error: "limited", weather_needed: extra }, 409);
          return json({ cells: [] });
        }
        const lats = new URL(url).searchParams.get("latitude")!.split(",");
        const items = lats.map((lat) => ({ latitude: Number(lat), hourly: { time: [1] } }));
        return json(items.length === 1 ? items[0] : items);
      }),
    );
    const line: [number, number][] = [
      [41.8, -87.6],
      [41.8, -104.6],
    ];
    await expect(api.heatmap([line], "2026-12-15T10:00:00Z", 35000)).resolves.toEqual({ cells: [] });
    expect(bodies).toHaveLength(3);
    expect(bodies[2].weather?.cells).toHaveLength(4);
  });

  it("reports the weather service's own reason when it refuses the browser too", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.startsWith("/api/")
          ? json({ error: "limited", weather_needed: needed }, 409)
          : json({ error: true, reason: "Minutely API request limit exceeded." }, 429),
      ),
    );
    await expect(
      api.heatmap(
        [
          [
            [41.8, -87.6],
            [41.8, -104.6],
          ],
        ],
        "2026-12-15T10:00:00Z",
        35000,
      ),
    ).rejects.toThrow("Minutely API request limit exceeded.");
  });
  it("sends at most two forecast requests at once and retries one refused as too busy", async () => {
    BUSY_RETRY_MS.splice(0, BUSY_RETRY_MS.length, 0, 0);
    const five = {
      ...needed,
      cells: needed.cells.concat([
        [42.0, -89.0],
        [42.1, -89.4],
      ]),
      chunk_size: 1,
    };
    let inFlight = 0;
    let most = 0;
    let meteoCalls = 0;
    let planCalls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.startsWith("/api/plan")) {
          planCalls++;
          return planCalls === 1 ? json({ error: "limited", weather_needed: five }, 409) : json({ routes: [] });
        }
        const n = ++meteoCalls;
        inFlight++;
        most = Math.max(most, inFlight);
        await new Promise((r) => setTimeout(r, 5));
        inFlight--;
        if (n === 1) return json({ error: true, reason: "Too many concurrent requests" }, 429);
        const lat = Number(new URL(url).searchParams.get("latitude"));
        return json({ latitude: lat, hourly: { time: [1] } });
      }),
    );
    const out = await api.plan({
      origin: { label: "Chicago, IL" },
      destination: { label: "Denver, CO" },
      departure_local: "2026-12-15T10:00",
      load_weight_lb: 35000,
      checkpoint_interval_miles: 25,
      hos_breaks: true,
    });
    expect(out).toEqual({ routes: [] });
    expect(most).toBe(2);
    expect(meteoCalls).toBe(6); // five chunks, one sent twice
  });
});
