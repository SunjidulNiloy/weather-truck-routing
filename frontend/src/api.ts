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
