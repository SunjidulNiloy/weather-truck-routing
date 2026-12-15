import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "./api";
import ForecastPanel from "./components/ForecastPanel";
import MapView from "./components/MapView";
import RiskGuide from "./components/RiskGuide";
import RouteList from "./components/RouteList";
import TripForm, { type TripFormValues } from "./components/TripForm";
import { nextFullHour, zoneAbbr, zonedInputValue } from "./lib/format";
import { TimeZoneContext, originPlaceName } from "./lib/timezone";
import type { Checkpoint, HeatVariable, HeatmapResponse, PlanResponse } from "./types";

const FIELD_NAMES: Record<string, string> = {
  origin: "Origin",
  destination: "Destination",
  departure_time: "Departure",
  load_weight_lb: "Load weight",
  checkpoint_interval_miles: "Checkpoint spacing",
};

function flattenFieldErrors(
  fields?: Record<string, unknown>,
  field?: string,
  message?: string,
): Record<string, string> {
  const out: Record<string, string> = {};
  if (field && message) out[field] = message;
  for (const [k, v] of Object.entries(fields ?? {})) {
    const text = Array.isArray(v)
      ? v.join(" ")
      : typeof v === "object" && v
        ? Object.values(v).flat().join(" ")
        : String(v);
    out[k] = `${FIELD_NAMES[k] ?? k}: ${text}`;
  }
  return out;
}

// The default origin's zone, so the default departure is "next hour in Chicago".
const DEFAULT_ORIGIN_TZ = "America/Chicago";

export default function App() {
  const [demoMode, setDemoMode] = useState(false);
  const [form, setForm] = useState<TripFormValues>(() => ({
    origin: { label: "Chicago, IL", tz: DEFAULT_ORIGIN_TZ },
    destination: { label: "Denver, CO" },
    departure: zonedInputValue(nextFullHour(), DEFAULT_ORIGIN_TZ),
    loadLb: "35000",
    interval: 25,
    hos: true,
  }));
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [planLoading, setPlanLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const [heat, setHeat] = useState<HeatmapResponse | null>(null);
  const [heatLoading, setHeatLoading] = useState(false);
  const [heatError, setHeatError] = useState<string | null>(null);
  const [heatVisible, setHeatVisible] = useState(true);
  const [variable, setVariable] = useState<HeatVariable>("risk");
  const [hour, setHour] = useState(0);
  const [focus, setFocus] = useState<{ routeId: string; cp: Checkpoint } | null>(null);

  const inflight = useRef<AbortController | null>(null);

  useEffect(() => {
    api
      .config()
      .then((c) => setDemoMode(c.demo_mode))
      .catch(() => undefined);
  }, []);

  const loadHeatmap = useCallback((p: PlanResponse, signal: AbortSignal) => {
    setHeatLoading(true);
    setHeatError(null);
    api
      .heatmap(
        p.routes.map((r) => r.geometry),
        p.departure,
        p.load_weight_lb,
        signal,
      )
      .then(setHeat)
      .catch((e: Error) => {
        if (e.name !== "AbortError") setHeatError(e.message);
      })
      .finally(() => {
        if (!signal.aborted) setHeatLoading(false);
      });
  }, []);

  const submit = useCallback(() => {
    const load = Number(form.loadLb);
    const errs: Record<string, string> = {};
    if (!form.origin.label.trim()) errs.origin = "Enter an origin.";
    if (!form.destination.label.trim()) errs.destination = "Enter a destination.";
    if (!Number.isFinite(load) || load < 0) errs.load_weight_lb = "Enter the load weight in pounds.";
    if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(form.departure)) errs.departure_time = "Pick a departure date and time.";
    setFieldErrors(errs);
    if (Object.keys(errs).length) return;

    inflight.current?.abort();
    const ctrl = new AbortController();
    inflight.current = ctrl;
    setPlanLoading(true);
    setError(null);
    setHeat(null);
    setFocus(null);
    api
      .plan(
        {
          origin: form.origin,
          destination: form.destination,
          departure_local: form.departure.slice(0, 16),
          load_weight_lb: load,
          checkpoint_interval_miles: form.interval,
          hos_breaks: form.hos,
        },
        ctrl.signal,
      )
      .then((p) => {
        setPlan(p);
        setSelectedId(p.recommendation.route_id);
        // On phones the map sits above the form: bring it into view.
        if (window.matchMedia("(max-width: 860px)").matches) window.scrollTo({ top: 0, behavior: "smooth" });
        setHour(0);
        loadHeatmap(p, ctrl.signal);
      })
      .catch((e: Error) => {
        if (e.name === "AbortError") return;
        const fieldErrs =
          e instanceof ApiError && e.status === 400 ? flattenFieldErrors(e.fields, e.field, e.message) : {};
        if (Object.keys(fieldErrs).length) {
          setFieldErrors(fieldErrs);
        } else {
          setError(e.message);
        }
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setPlanLoading(false);
      });
  }, [form, loadHeatmap]);

  const onPickCheckpoint = useCallback((routeId: string, cp: Checkpoint) => {
    setSelectedId(routeId);
    setFocus({ routeId, cp });
    if (cp.elapsed_s <= 48 * 3600) setHour(cp.elapsed_s / 3600);
  }, []);
  const onFocusClose = useCallback(() => setFocus(null), []);
  const selected = plan?.routes.find((r) => r.id === selectedId) ?? null;

  return (
    <TimeZoneContext.Provider value={plan?.origin.tz}>
      <div className="app">
        <aside className="panel">
          <header className="brand">
            <div className="logo" aria-hidden>
              ⛟
            </div>
            <div>
              <h1>Weather-Aware Truck Routing</h1>
              <p>Pick the safest route by weather, load and travel time.</p>
            </div>
          </header>

          {demoMode && <p className="demo-banner">Demo mode: roads and weather are synthetic, not real forecasts.</p>}

          <TripForm
            values={form}
            onChange={setForm}
            onSubmit={submit}
            loading={planLoading}
            fieldErrors={fieldErrors}
          />

          {error && (
            <p className="error-box" role="alert">
              {error}
            </p>
          )}

          {plan ? (
            <>
              <RouteList
                plan={plan}
                selectedId={selectedId}
                onSelect={setSelectedId}
                onPickCheckpoint={onPickCheckpoint}
              />
              <p className="muted small tz-note">
                Times are local time at the origin, {originPlaceName(plan.origin.label, plan.origin.tz)} (
                {zoneAbbr(plan.origin.tz, new Date(plan.departure))}).
              </p>
              <RiskGuide />
            </>
          ) : (
            !planLoading && (
              <div className="empty">
                <p>
                  Enter a trip to compare three routes. Weather is checked along each one at the time the truck will
                  actually be there, and the route with the least dangerous driving is recommended.
                </p>
                <RiskGuide open />
              </div>
            )
          )}
        </aside>

        <main className="map-area">
          <MapView
            plan={plan}
            selectedId={selectedId}
            onSelect={setSelectedId}
            heat={heat}
            heatVisible={heatVisible}
            variable={variable}
            hour={hour}
            focus={focus}
            onFocusClose={onFocusClose}
          />
          {planLoading && (
            <div className="map-loading" role="status">
              <span className="spinner dark" aria-hidden /> Finding routes and checking forecasts…
            </div>
          )}
          {plan && (
            <ForecastPanel
              heat={heat}
              loading={heatLoading}
              error={heatError}
              departure={plan.departure}
              hour={hour}
              onHour={setHour}
              variable={variable}
              onVariable={setVariable}
              visible={heatVisible}
              onVisible={setHeatVisible}
              selected={selected}
              onRetry={() => {
                const ctrl = new AbortController();
                inflight.current = ctrl;
                loadHeatmap(plan, ctrl.signal);
              }}
            />
          )}
        </main>
      </div>
    </TimeZoneContext.Provider>
  );
}
