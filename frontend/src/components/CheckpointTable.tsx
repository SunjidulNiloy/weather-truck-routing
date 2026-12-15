import { formatRate, formatTime, formatWind } from "../lib/format";
import type { Checkpoint } from "../types";
import RiskChip from "./RiskChip";

interface Props {
  checkpoints: Checkpoint[];
  onPick: (cp: Checkpoint) => void;
}

export default function CheckpointTable({ checkpoints, onPick }: Props) {
  return (
    <div className="cp-table-wrap">
      <table className="cp-table">
        <thead>
          <tr>
            <th>Mile</th>
            <th>ETA</th>
            <th title="Sustained wind, with gusts when notably higher">Wind mph</th>
            <th title="Rain in inches per hour">Rain</th>
            <th title="Snow in inches per hour">Snow</th>
            <th>Risk</th>
          </tr>
        </thead>
        <tbody>
          {checkpoints.map((cp) => {
            const w = cp.weather;
            const why = cp.risk.factors.find((f) => f.note)?.note;
            return (
              <tr key={cp.index} onClick={() => onPick(cp)} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && onPick(cp)}>
                <td>{Math.round(cp.mile)}</td>
                <td>{formatTime(cp.eta)}</td>
                <td>{w ? formatWind(w.wind_mph, w.gust_mph) : "–"}</td>
                <td>{w ? formatRate(w.rain_in_hr) : "–"}</td>
                <td>{w ? formatRate(w.snow_in_hr) : "–"}</td>
                <td title={why ?? undefined}>
                  <RiskChip level={cp.risk.level} small />
                  {why ? <span className="load-flag" aria-label="Load rule applied">⚖</span> : null}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
