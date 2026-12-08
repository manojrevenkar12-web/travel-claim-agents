import type { Summary } from "../../data/types";

export function Heldout({ claims }: { claims: Summary["claims"] }) {
  if (!claims.length) return <p className="muted">The held-out seeds have not run yet. The claims are written in configs/claims.json first.</p>;
  return (
    <ul className="claims-list">
      {claims.map((c) => (
        <li key={c.id}>
          <span aria-label={c.held ? "held" : "missed"} className={c.held ? "mark-ok" : "mark-bad"}>
            {c.held ? "✓" : "✗"}
          </span>
          <span>{c.text}</span>
          <span className="num muted">{Number(c.value.toPrecision(3)).toLocaleString("en-GB")}</span>
        </li>
      ))}
    </ul>
  );
}
