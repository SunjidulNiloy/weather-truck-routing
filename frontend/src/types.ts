// Shapes returned by the Django API (see backend/routing/planner.py and heatmap.py).

export type RiskLevel = 0 | 1 | 2 | 3 | 4; // Low, Moderate, High, Severe, No Travel

export interface Place {
  label: string;
  lat: number;
  lon: number;
  tz?: string; // IANA time zone, e.g. "America/Chicago"
}

export interface PlaceInputValue {
  label: string;
  lat?: number;
  lon?: number;
  tz?: string;
}

export interface Weather {
  wind_mph: number;
  gust_mph: number | null;
  rain_in_hr: number;
  snow_in_hr: number;
  temperature_f: number | null;
}

export interface RiskFactor {
  name: "wind" | "rain" | "snow";
  value: number;
  level: RiskLevel;
  label: string;
  note: string | null;
}

export interface Checkpoint {
  index: number;
  mile: number;
  lat: number;
  lon: number;
  eta: string;
  elapsed_s: number;
  segment_start_mile: number;
  segment_end_mile: number;
  segment_miles: number;
  path: [number, number][];
  weather: Weather | null;
  risk: { level: RiskLevel | null; label: string; factors: RiskFactor[]; drivers: string[] };
}

export interface RestStop {
  kind: "break" | "rest";
  lat: number;
  lon: number;
  mile: number;
  start: string;
  duration_s: number;
}

export type LevelKey = "low" | "moderate" | "high" | "severe" | "no_travel";

export interface RiskSummary {
  miles_by_level: Record<LevelKey, number>;
  unknown_miles: number;
  average_risk: number;
  max_level: RiskLevel | null;
  max_label: string;
}

export interface RouteOption {
  id: string;
  name: string;
  via: string;
  distance_miles: number;
  drive_duration_s: number;
  duration_s: number;
  departure: string;
  arrival: string;
  geometry: [number, number][];
  checkpoints: Checkpoint[];
  rest_stops: RestStop[];
  track: [number, number, number][]; // [elapsed_s, lat, lon]
  risk_summary: RiskSummary;
  rank: number;
  recommended: boolean;
}

export interface PlanResponse {
  origin: Place & { tz: string };
  destination: Place & { tz: string };
  departure: string;
  load_weight_lb: number;
  checkpoint_interval_miles: number;
  hos_breaks: boolean;
  demo_mode: boolean;
  routes: RouteOption[];
  recommendation: { route_id: string; ranking: string[]; reasons: string[]; warnings: string[] };
}

export type HeatVariable = "risk" | "wind_mph" | "rain_in_hr" | "snow_in_hr";

export interface HeatmapResponse {
  grid: { cols: number; rows: number; west: number; east: number; north: number; south: number; cell_miles: number };
  cells: number[];
  times: string[];
  layers: Record<HeatVariable, (number | null)[][]>;
}

export interface PlanRequest {
  origin: PlaceInputValue;
  destination: PlaceInputValue;
  /** Wall-clock time at the origin ("2026-12-15T17:00"); the API applies the origin's time zone. */
  departure_local: string;
  load_weight_lb: number;
  checkpoint_interval_miles: number;
  hos_breaks: boolean;
}

export interface AppConfig {
  demo_mode: boolean;
  checkpoint_intervals: number[];
  max_days_ahead: number;
  corridor_miles: number;
  truck_max_speed_mph: number;
}
