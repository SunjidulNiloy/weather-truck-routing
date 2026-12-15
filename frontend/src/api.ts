import type { AppConfig, HeatmapResponse, Place, PlanRequest, PlanResponse } from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public fields?: Record<string, unknown>,
    public field?: string,
  ) {
    super(message);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError("Can't reach the server. Check your connection and try again.", 0);
  }
  const body = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new ApiError(body.error ?? `Request failed (HTTP ${resp.status})`, resp.status, body.fields, body.field);
  }
  return body as T;
}

export const api = {
  config: () => call<AppConfig>("/api/config"),
  geocode: (q: string, signal?: AbortSignal) =>
    call<{ results: Place[] }>(`/api/geocode?q=${encodeURIComponent(q)}`, { signal }).then((r) => r.results),
  plan: (req: PlanRequest, signal?: AbortSignal) =>
    call<PlanResponse>("/api/plan", { method: "POST", body: JSON.stringify(req), signal }),
  heatmap: (routes: [number, number][][], departure_time: string, load_weight_lb: number, signal?: AbortSignal) =>
    call<HeatmapResponse>("/api/heatmap", {
      method: "POST",
      body: JSON.stringify({ routes, departure_time, load_weight_lb }),
      signal,
    }),
};
