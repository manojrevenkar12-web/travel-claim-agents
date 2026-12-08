import type { Example, Summary } from "./data/types";
import { useJson } from "./data/useJson";
import { Desk } from "./features/desk/Desk";
import { Evals } from "./features/evals/Evals";
import "./features/features.css";
import { Heldout } from "./features/heldout/Heldout";
import { Scoreboard } from "./features/scoreboard/Scoreboard";
import { one, pct } from "./ui/format";

const HINT = "Run `uv run tca dev`, then `uv run tca readme`.";

export default function App() {
  const { state, reload } = useJson<Summary>("data/summary.json", HINT);
  const ex = useJson<Example[]>("data/examples.json", HINT);
  if (state.status === "loading")
    return (
      <main className="page" role="status" aria-label="Loading results">
        <div className="skeleton" style={{ height: 140, width: "70%", marginBottom: 32 }} />
        <div className="skeleton" style={{ height: 320 }} />
      </main>
    );
  if (state.status === "error")
    return (
      <main className="page state" role="alert">
        <h2>The results did not load</h2>
        <p>{state.message}</p>
        <button className="retry" onClick={reload}>
          Try again
        </button>
      </main>
    );
  const r = state.data;
  const d = r.summary.designs;
  return (
    <main className="page">
      <header className="hero">
        <p className="where">
          Claims desk · {r.summary.claims.toLocaleString("en-GB")} simulated travel claims in {Object.keys(r.summary.languages).length} languages ·{" "}
          {r.split === "heldout" ? "held-out" : "dev"} seeds {r.seeds.join(", ")}
        </p>
        <h1>
          {one(d.platform.wrong_per_1000)} claims in 1,000 end wrong. <span className="was">With OCR templates and rules, {one(d.rules_rpa.wrong_per_1000)}.</span>
        </h1>
        <div className="facts">
          <div className="fact">
            <b className="num">{pct(d.platform.straight_through)}</b>
            <span>paid with no person involved</span>
          </div>
          <div className="fact">
            <b className="num">{pct(r.summary.minutes_saved_share)}</b>
            <span>of handler time saved against working every claim by hand</span>
          </div>
          <div className="fact">
            <b className="num">{d.platform.auto_denials}</b>
            <span>claims denied by the machine. Every denial is a person's.</span>
          </div>
        </div>
      </header>

      <section className="section" aria-labelledby="desk">
        <h2 id="desk">A prepared claim</h2>
        <p>The documents as the customer sent them, and what code checked before anyone looked. Highlighted text is the evidence a reader quoted.</p>
        {ex.state.status === "ready" ? (
          <Desk examples={ex.state.data} />
        ) : ex.state.status === "error" ? (
          <p role="note" className="muted">
            Example claims are not available: {ex.state.message}
          </p>
        ) : (
          <div className="skeleton" style={{ height: 360 }} />
        )}
      </section>

      <section className="section" aria-labelledby="designs">
        <h2 id="designs">Four designs on the same claims</h2>
        <Scoreboard designs={d} />
      </section>

      <section className="section" aria-labelledby="readers">
        <h2 id="readers">The readers, language by language</h2>
        <p>A model change ships only if no field and no language gets worse. The cheaper upgrade is better on average and is blocked for Portuguese.</p>
        <Evals evals={r.evals} />
      </section>

      <section className="section" aria-labelledby="claims">
        <h2 id="claims">Claims written before the held-out run</h2>
        <Heldout claims={r.claims} />
      </section>
    </main>
  );
}
