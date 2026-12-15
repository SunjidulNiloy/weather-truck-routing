import { LEVELS, RISK_TABLE } from "../lib/risk";

export default function RiskGuide({ open }: { open?: boolean }) {
  return (
    <details className="guide" open={open}>
      <summary>How risk is scored</summary>
      <table className="guide-table">
        <thead>
          <tr>
            <th />
            {LEVELS.map((l) => (
              <th key={l.key}>
                <span className="dot" style={{ background: l.color }} />
                {l.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {RISK_TABLE.map((row) => (
            <tr key={row.name}>
              <th>
                {row.name} <small>{row.unit}</small>
              </th>
              {row.bands.map((b) => (
                <td key={b}>{b}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <ul className="small">
        <li>Each checkpoint takes the worst of wind, rain and snow at the truck's arrival time there.</li>
        <li>
          Heavy loads: 45–54 mph wind with over 30,000 lb is <b>No Travel</b>; 35–44 mph with over 40,000 lb is{" "}
          <b>Severe</b>. 55 mph or more is No Travel for any load.
        </li>
        <li>
          Routes are ranked by fewest No Travel miles, then fewest Severe miles, fewest High miles, lowest average risk,
          and shortest travel time.
        </li>
        <li>Each checkpoint covers the road halfway to its neighbours, so the miles add up to the whole trip.</li>
      </ul>
    </details>
  );
}
