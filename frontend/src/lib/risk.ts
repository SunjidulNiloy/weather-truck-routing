import type { LevelKey, RiskLevel } from "../types";

// color: fill; text: text drawn on that fill; ink: the level's colour as text on white.
export const LEVELS: { level: RiskLevel; key: LevelKey; label: string; color: string; text: string; ink: string }[] = [
  { level: 0, key: "low", label: "Low", color: "#22c55e", text: "#14532d", ink: "#15803d" },
  { level: 1, key: "moderate", label: "Moderate", color: "#facc15", text: "#713f12", ink: "#a16207" },
  { level: 2, key: "high", label: "High", color: "#fb923c", text: "#7c2d12", ink: "#c2410c" },
  { level: 3, key: "severe", label: "Severe", color: "#ef4444", text: "#ffffff", ink: "#dc2626" },
  { level: 4, key: "no_travel", label: "No Travel", color: "#111827", text: "#ffffff", ink: "#111827" },
];

export const UNKNOWN_COLOR = "#94a3b8";

export function levelColor(level: RiskLevel | null | undefined): string {
  return level == null ? UNKNOWN_COLOR : LEVELS[level].color;
}

export function levelText(level: RiskLevel | null | undefined): string {
  return level == null ? "#ffffff" : LEVELS[level].text;
}

export function levelInk(level: RiskLevel | null | undefined): string {
  return level == null ? "#64748b" : LEVELS[level].ink;
}

export function levelLabel(level: RiskLevel | null | undefined): string {
  return level == null ? "No forecast" : LEVELS[level].label;
}

/** Identity colours for routes A, B, C (kept apart from the risk palette). */
export const ROUTE_COLORS: Record<string, string> = { A: "#2563eb", B: "#9333ea", C: "#0f766e" };

/** The brief's risk table, for the in-app guide. */
export const RISK_TABLE = [
  { name: "Wind", unit: "mph", bands: ["<25", "25–34", "35–44", "45–54", "≥55"] },
  { name: "Rain", unit: "in/hr", bands: ["<0.10", "0.10–0.25", "0.25–0.50", "0.50–1.00", ">1.00"] },
  { name: "Snow", unit: "in/hr", bands: ["<0.5", "0.5–1.0", "1.0–2.0", "2.0–3.0", ">3.0"] },
];
