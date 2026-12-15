import { levelColor, levelLabel, levelText } from "../lib/risk";
import type { RiskLevel } from "../types";

export default function RiskChip({ level, small }: { level: RiskLevel | null; small?: boolean }) {
  return (
    <span
      className={small ? "chip small" : "chip"}
      style={{ background: levelColor(level), color: levelText(level) }}
    >
      {levelLabel(level)}
    </span>
  );
}
