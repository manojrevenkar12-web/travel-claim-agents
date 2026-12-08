import type { Summary } from "../../data/types";
import { LANG, pct } from "../../ui/format";

const RUNS: [string, string][] = [
  ["small_v2", "Small model (transcribes today)"],
  ["small_next_v2", "Cheaper upgrade, small_next"],
  ["large_v2", "Large model (reads medical reports)"],
];

export function Evals({ evals }: { evals: Summary["evals"] }) {
  const langs = Object.keys(evals.runs.small_v2.by_language);
  const gate = evals.gates.small_to_small_next;
  return (
    <>
      <div className="scroll">
        <table className="heat">
          <thead>
            <tr>
              <th scope="col">Share of fields read right</th>
              {langs.map((l) => (
                <th scope="col" key={l}>
                  {LANG[l] ?? l}
                </th>
              ))}
              <th scope="col">$ per 1,000 documents</th>
            </tr>
          </thead>
          <tbody>
            {RUNS.map(([k, label]) => (
              <tr key={k}>
                <th scope="row">{label}</th>
                {langs.map((l) => {
                  const bad = k === "small_next_v2" && gate.languages[l]?.regressed;
                  return (
                    <td key={l} className={`cell${bad ? " bad" : ""}`} title={bad ? "Regressed against the small model" : undefined}>
                      {pct(evals.runs[k].by_language[l], 1)}
                    </td>
                  );
                })}
                <td className="cell">${evals.runs[k].usd_per_1000_docs.toFixed(3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="gates">
        {Object.entries(evals.gates).map(([k, g]) => (
          <li key={k}>
            {k.replace(/_/g, " ")}: <span className={g.pass ? "passes" : "blocked"}>{g.pass ? "ships" : "blocked"}</span>
            {g.regressed.length > 0 && <> because {g.regressed.map((r) => LANG[r.split(":")[1]] ?? r.split(":")[1].replace(/_/g, " ")).join(", ")} got worse</>}
          </li>
        ))}
      </ul>
    </>
  );
}
