import { zoneAbbr } from "../lib/format";
import { originPlaceName } from "../lib/timezone";
import type { PlaceInputValue } from "../types";
import PlaceInput from "./PlaceInput";

export interface TripFormValues {
  origin: PlaceInputValue;
  destination: PlaceInputValue;
  departure: string; // datetime-local value
  loadLb: string;
  interval: number;
  hos: boolean;
}

interface Props {
  values: TripFormValues;
  onChange: (v: TripFormValues) => void;
  onSubmit: () => void;
  loading: boolean;
  fieldErrors: Record<string, string>;
}

const INTERVALS = [10, 25, 50];

export default function TripForm({ values, onChange, onSubmit, loading, fieldErrors }: Props) {
  const set = <K extends keyof TripFormValues>(k: K, v: TripFormValues[K]) => onChange({ ...values, [k]: v });

  return (
    <form
      className="trip-form"
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
    >
      <div className="places">
        <PlaceInput
          label="Origin"
          placeholder="City, address or lat, lon"
          value={values.origin}
          onChange={(v) => set("origin", v)}
          invalid={!!fieldErrors.origin}
        />
        <button
          type="button"
          className="swap"
          title="Swap origin and destination"
          aria-label="Swap origin and destination"
          onClick={() => onChange({ ...values, origin: values.destination, destination: values.origin })}
        >
          ⇅
        </button>
        <PlaceInput
          label="Destination"
          placeholder="City, address or lat, lon"
          value={values.destination}
          onChange={(v) => set("destination", v)}
          invalid={!!fieldErrors.destination}
        />
      </div>

      <div className="row">
        <div className="field">
          <label htmlFor="departure">Departure (local time)</label>
          <input
            id="departure"
            type="datetime-local"
            required
            value={values.departure}
            onChange={(e) => set("departure", e.target.value)}
            aria-invalid={!!fieldErrors.departure_time || undefined}
            aria-describedby="departure-hint"
          />
          <p id="departure-hint" className="departure-hint">
            {values.origin.tz
              ? `${originPlaceName(values.origin.label, values.origin.tz)} time (${zoneAbbr(values.origin.tz)})`
              : "Time zone set from the origin"}
          </p>
        </div>
        <div className="field">
          <label htmlFor="load">Load weight (lb)</label>
          <input
            id="load"
            type="number"
            min={0}
            max={120000}
            step={500}
            required
            inputMode="numeric"
            value={values.loadLb}
            onChange={(e) => set("loadLb", e.target.value)}
            aria-invalid={!!fieldErrors.load_weight_lb || undefined}
          />
        </div>
      </div>

      <div className="row align-end">
        <div className="field">
          <span className="label" id="interval-label">
            Weather checkpoint every
          </span>
          <div className="segmented" role="radiogroup" aria-labelledby="interval-label">
            {INTERVALS.map((mi) => (
              <button
                type="button"
                key={mi}
                role="radio"
                aria-checked={values.interval === mi}
                className={values.interval === mi ? "on" : undefined}
                onClick={() => set("interval", mi)}
              >
                {mi} mi
              </button>
            ))}
          </div>
        </div>
        <label className="check" title="30-minute break after 8 h driving, 10-hour rest after 11 h">
          <input type="checkbox" checked={values.hos} onChange={(e) => set("hos", e.target.checked)} />
          Rest breaks (HOS)
        </label>
      </div>

      {Object.entries(fieldErrors).map(([k, msg]) => (
        <p key={k} className="field-error">
          {msg}
        </p>
      ))}

      <button type="submit" className="primary" disabled={loading}>
        {loading ? <span className="spinner" aria-hidden /> : null}
        {loading ? "Checking routes and forecasts…" : "Find the safest route"}
      </button>
    </form>
  );
}
