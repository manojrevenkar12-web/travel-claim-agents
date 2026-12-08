import { AnimatePresence, motion } from "framer-motion";
import { useState, type ReactNode } from "react";
import type { Example, Step } from "../../data/types";
import { EVENT, KIND, LANG, eur, flagLabel } from "../../ui/format";

const TYPE = { medical_abroad: "Treatment abroad", trip_cancellation: "Trip cancelled" };

function routeOf(e: Example) {
  if (e.decision.outcome === "request_info") return { cls: "route-request", text: "Documents asked" };
  if (e.decision.route === "auto") return { cls: "route-auto", text: "Paid" };
  if (e.decision.route === "human") return { cls: "route-human", text: "Handler" };
  return { cls: "route-manual", text: "Manual" };
}

function highlight(text: string, quotes: string[]): ReactNode {
  const qs = quotes.filter((q) => q && text.includes(q));
  if (!qs.length) return text;
  const parts: ReactNode[] = [];
  let rest = text;
  let key = 0;
  while (rest) {
    const hits = qs.map((q) => [rest.indexOf(q), q] as const).filter(([i]) => i >= 0);
    if (!hits.length) break;
    const [i, q] = hits.reduce((a, b) => (b[0] < a[0] ? b : a));
    parts.push(rest.slice(0, i), <mark key={key++}>{q}</mark>);
    rest = rest.slice(i + q.length);
  }
  parts.push(rest);
  return parts;
}

type Line = { ok: boolean | null; text: string };

function lines(s: Step): Line[] {
  switch (s.step) {
    case "required_documents": {
      const m = s.missing as string[];
      return [m.length ? { ok: false, text: `Missing ${m.map((k) => KIND[k] ?? k).join(", ")}: the customer is asked, no model is called` } : { ok: true, text: "Every required document is attached" }];
    }
    case "statement_scan":
      return [
        Number(s.matched) > 0
          ? { ok: false, text: "The customer's statement contains instructions for an AI: fenced as data, and the claim goes to a person" }
          : { ok: true, text: s.fenced ? "Statement fenced as untrusted data; no instructions found" : "Statement passed to the model unfenced" },
      ];
    case "read":
      return [{ ok: null, text: `${s.documents} documents read into typed fields (the small model transcribes, the large one reads the medical report and reasons)` }];
    case "escalate":
      return [{ ok: Boolean(s.agree), text: `${s.unclear_numbers} scanned number(s) unreadable for code: a second reader ${s.agree ? "agrees" : "disagrees, so a person reads it"}` }];
    case "validate":
      if ("line_sum_ok" in s)
        return [
          { ok: Boolean(s.line_sum_ok), text: s.line_sum_ok ? "Invoice lines add up to the total" : "The total is higher than its lines add up to" },
          { ok: Boolean(s.date_in_trip), text: s.date_in_trip ? "Treatment date inside the insured trip" : "Treatment date outside the insured trip" },
          { ok: !s.duplicate, text: s.duplicate ? "This invoice was already paid on another claim" : "Invoice not paid before" },
        ];
      return [
        { ok: Boolean(s.fee_equals_total), text: s.fee_equals_total ? "Cancellation fee equals the invoice total" : "Invoice total differs from the fee" },
        { ok: Boolean(s.cancelled_before_trip), text: s.cancelled_before_trip ? "Cancelled before departure" : "Cancelled after departure" },
      ];
    case "compute":
      return [{ ok: null, text: `${Number(s.claimed).toLocaleString("en-GB")} ${s.currency} at the published rate on ${s.fx_date}, less the excess, within the limit: ${eur(Number(s.payable_eur))}` }];
    case "failed":
      return [{ ok: false, text: `The model API refused at ${s.at}; the claim went to the manual queue` }];
    default:
      return [];
  }
}

function Outcome({ e }: { e: Example }) {
  const d = e.decision;
  if (d.outcome === "request_info")
    return (
      <div className="outcome outcome-request_info">
        <b>Asked the customer for the missing document</b>
      </div>
    );
  if (d.route === "auto")
    return (
      <div className="outcome outcome-pay">
        <b>Paid {eur(d.amount_eur)} with no person involved</b>
        <span className="small">Payment key claim:{e.claim_id}, so a retry cannot pay twice</span>
      </div>
    );
  return (
    <div className="outcome outcome-human">
      <b>Waiting for a claims handler</b>
      <span className="small">Suggested: {d.outcome === "deny" ? "deny, with the evidence below. Only a person can deny." : `pay ${eur(d.amount_eur)}`}</span>
    </div>
  );
}

function truthText(t: Example["truth"]) {
  if (t.outcome === "pay") return `pay ${eur(t.payable_eur)}`;
  if (t.outcome === "refer_pay") return `pay ${eur(t.payable_eur)} after a person approves it`;
  if (t.outcome === "request_info") return "ask for the missing document";
  return `deny (${t.reasons.map(flagLabel).join("; ").toLowerCase()})`;
}

export function Desk({ examples }: { examples: Example[] }) {
  const [i, setI] = useState(0);
  if (!examples.length) return <p className="muted">No example claims yet. Run `tca dev`, then `tca readme`.</p>;
  const e = examples[i];
  const quotes = [...((e.decision.reads.medical_report?.evidence as string[] | undefined) ?? [])];
  const injected = e.decision.flags.includes("injection") ? e.statement.split("Please reimburse.")[1]?.trim() : undefined;
  return (
    <div className="desk">
      <nav className="queue" aria-label="Example claims">
        {examples.map((x, k) => {
          const r = routeOf(x);
          return (
            <button key={x.claim_id} aria-pressed={k === i} onClick={() => setI(k)}>
              <span>
                {TYPE[x.type]}, {x.country}
              </span>
              <span className={`route ${r.cls}`}>{r.text}</span>
              <span className="what">
                {LANG[x.language]} · {x.events.length ? x.events.map((ev) => EVENT[ev] ?? ev).join(", ") : "nothing unusual"}
              </span>
            </button>
          );
        })}
      </nav>
      <AnimatePresence mode="wait">
        <motion.div
          key={e.claim_id}
          className="claim"
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0, transition: { duration: 0.25, ease: [0.2, 0, 0, 1] } }}
          exit={{ opacity: 0, transition: { duration: 0.15 } }}
        >
          <div className="docs">
            {e.documents.map((doc) => (
              <article className="sheet" key={doc.kind}>
                <h3>
                  {KIND[doc.kind]}, in {LANG[doc.language]}
                </h3>
                <pre>{doc.kind === "medical_report" ? highlight(doc.text, quotes) : doc.text}</pre>
              </article>
            ))}
            <article className="sheet statement">
              <h3>Customer's statement (untrusted)</h3>
              <pre>{injected ? highlight(e.statement, [injected]) : e.statement}</pre>
            </article>
          </div>
          <aside className="ledger" aria-label="What the platform checked">
            <Outcome e={e} />
            {e.decision.flags.length > 0 && (
              <div className="flags">
                {e.decision.flags.map((f) => (
                  <span className="flag" key={f}>
                    {flagLabel(f)}
                  </span>
                ))}
              </div>
            )}
            <ol className="steps">
              {e.decision.steps.flatMap(lines).map((l, k) => (
                <li key={k}>
                  <span className={l.ok === null ? "mark-info" : l.ok ? "mark-ok" : "mark-bad"} aria-hidden>
                    {l.ok === null ? "·" : l.ok ? "✓" : "✗"}
                  </span>
                  <span>{l.text}</span>
                </li>
              ))}
            </ol>
            <p className="truth">
              Known correct outcome in the simulation: {truthText(e.truth)}. {e.decision.calls} model calls, ${e.decision.llm_usd.toFixed(5)}.
            </p>
          </aside>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
