import type { AppConfig, HeatmapResponse, Place, PlanRequest, PlanResponse } from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public fields?: Record<string, unknown>,
    public field?: string,
    public body?: Record<string, unknown>,
  ) {
    super(message);
  }
}

// Longest we wait for one answer. The server gives up on slow upstream
// services well before this, so hitting it means the connection is stuck.
const TIMEOUT_MS = 120_000;

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const ctrl = new AbortController();
  const outer = init?.signal;
  const onAbort = () => ctrl.abort();
  if (outer) {
    if (outer.aborted) ctrl.abort();
    else outer.addEventListener("abort", onAbort, { once: true });
  }
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    ctrl.abort();
  }, TIMEOUT_MS);
  let resp: Response;
  try {
    resp = await fetch(path, {
      ...init,
      signal: ctrl.signal,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch (err) {
    if (timedOut) throw new ApiError("The server took too long to answer. Please try again.", 0);
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError("Can't reach the server. Check your connection and try again.", 0);
  } finally {
    clearTimeout(timer);
    outer?.removeEventListener("abort", onAbort);
  }
  const body = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new ApiError(
      body.error ?? `Request failed (HTTP ${resp.status})`,
      resp.status,
      body.fields,
      body.field,
      body,
    );
  }
  return body as T;
}

/** What the server sends when Open-Meteo is refusing it (shared hosts hit the per-IP limit). */
export interface WeatherNeeded {
  url: string;
  params: Record<string, string>;
  cells: [number, number][];
  chunk_size: number;
}

/**
 * Fetch the listed forecasts from Open-Meteo in the browser, in the server's
 * exact query format, so the server can score them. Open-Meteo allows
 * cross-origin requests and counts them against the user's own address.
 */
export async function fetchForecasts(needed: WeatherNeeded, signal?: AbortSignal) {
  const chunks: [number, number][][] = [];
  for (let i = 0; i < needed.cells.length; i += needed.chunk_size)
    chunks.push(needed.cells.slice(i, i + needed.chunk_size));
  const parts = await Promise.all(
    chunks.map(async (chunk) => {
      const query = new URLSearchParams({
        ...needed.params,
        latitude: chunk.map((c) => c[0].toFixed(4)).join(","),
        longitude: chunk.map((c) => c[1].toFixed(4)).join(","),
      });
      let resp: Response;
      try {
        resp = await fetch(`${needed.url}?${query}`, { signal });
      } catch (err) {
        if ((err as Error).name === "AbortError") throw err;
        throw new ApiError("Can't reach the weather service. Check your connection and try again.", 0);
      }
      const body = await resp.json().catch(() => null);
      if (!resp.ok || body === null) {
        const reason =
          body && typeof body === "object" && "reason" in body ? String(body.reason) : `HTTP ${resp.status}`;
        throw new ApiError(`The weather service is unavailable right now (${reason}).`, resp.status);
      }
      const items: unknown[] = Array.isArray(body) ? body : [body];
      if (items.length !== chunk.length) throw new ApiError("The weather service returned an unexpected answer.", 502);
      return items;
    }),
  );
  return {
    start_date: needed.params.start_date,
    end_date: needed.params.end_date,
    cells: needed.cells,
    data: parts.flat(),
  };
}

/** POST, and if the server asks for forecasts, fetch them and send once more. */
async function postWithWeather<T>(path: string, payload: object, signal?: AbortSignal): Promise<T> {
  const send = (body: object) => call<T>(path, { method: "POST", body: JSON.stringify(body), signal });
  try {
    return await send(payload);
  } catch (err) {
    const needed =
      err instanceof ApiError && err.status === 409
        ? (err.body?.weather_needed as WeatherNeeded | undefined)
        : undefined;
    if (!needed) throw err;
    const weather = await fetchForecasts(needed, signal);
    return send({ ...payload, weather });
  }
}

export const api = {
  config: () => call<AppConfig>("/api/config"),
  geocode: (q: string, signal?: AbortSignal) =>
    call<{ results: Place[] }>(`/api/geocode?q=${encodeURIComponent(q)}`, {
      signal,
    }).then((r) => r.results),
  plan: (req: PlanRequest, signal?: AbortSignal) => postWithWeather<PlanResponse>("/api/plan", req, signal),
  heatmap: (routes: [number, number][][], departure_time: string, load_weight_lb: number, signal?: AbortSignal) =>
    postWithWeather<HeatmapResponse>("/api/heatmap", { routes, departure_time, load_weight_lb }, signal),
};
