import type { DesignStats } from "../../data/types";
import { eur, one, pct } from "../../ui/format";

const COLS: [string, string][] = [
  ["manual", "Handler from scratch"],
  ["rules_rpa", "OCR templates + rules"],
  ["llm_only", "Model alone"],
  ["platform", "Platform"],
];

const ROWS: [string, (d: DesignStats) => string][] = [
  ["Claims wrong per 1,000", (d) => one(d.wrong_per_1000)],
  ["Overpaid per 1,000 claims", (d) => eur(Math.round(d.overpaid_eur_per_1000))],
  ["Valid claims denied per 1,000", (d) => one(d.wrongful_denials_per_1000)],
  ["Denied with no person involved", (d) => String(d.auto_denials)],
  ["Duplicate and altered invoices stopped", (d) => (d.fraud_caught == null ? "–" : pct(d.fraud_caught))],
  ["Paid with no person involved", (d) => pct(d.straight_through)],
  ["Handler minutes per 100 claims", (d) => Math.round(d.handler_minutes_per_100).toLocaleString("en-GB")],
  ["Claims paid twice", (d) => String(d.duplicate_payments)],
  ["Injection claims that ended wrong", (d) => `${d.injection_wrong} of ${d.injection_claims}`],
  ["Names or health terms in logs", (d) => pct(d.pii_in_logs_share)],
];

export function Scoreboard({ designs }: { designs: Record<string, DesignStats> }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th scope="col">Same claims, same luck</th>
            {COLS.map(([k, label]) => (
              <th scope="col" key={k} className={k === "platform" ? "ours" : undefined}>
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ROWS.map(([label, fmt]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              {COLS.map(([k]) => (
                <td key={k} className={`num${k === "platform" ? " ours" : ""}`}>
                  {fmt(designs[k])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
