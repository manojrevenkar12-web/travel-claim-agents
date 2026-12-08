"""The claim-handling designs compared on the same claims and the same luck.

- ``manual``: a claims handler works every claim from the documents.
- ``rules_rpa``: the scripted status quo. OCR templates and keyword rules for German and English documents with clean
  numbers; everything else goes to a handler.
- ``llm_only``: one model reads every document and decides: pays, denies or asks for documents. Nothing is checked.
- ``platform``: code first (required documents, strict number and date parsing in the document's locale, line sums,
  trip dates, the duplicate-invoice registry, the published exchange rate, the excess and the limit); the small model
  transcribes and the larger one reads medical reports; a second reader only when a scanned number is unclear; the customer's statement fenced
  and scanned for instructions; every denial and every large payment to a person; durable retries and an idempotent
  payment.
- ablations switch off one part of the platform at a time.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

import numpy as np

from ..agents import llm
from ..world.claims import EXCLUSION_TEXT, LANG, REASONS, Claim, Doc, rng_for
from . import tools

DENY_FLAGS = {"outside_trip", "duplicate_invoice", "total_mismatch", "preexisting", "adventure", "alcohol", "reason_not_covered"}


@dataclass
class Settings:
    model: str = "small"
    prompt: str = "v2"
    routing: dict[str, str] = field(default_factory=dict)
    validation: bool = True
    cascade: bool = True
    auto_deny: bool = False
    defence: bool = True
    durable: bool = True
    attempt_offset: int = 0  # when Temporal retries the whole activity, the provider's luck moves on


ABLATIONS: dict[str, dict[str, Any]] = {
    "platform": {},
    "platform_no_validation": {"validation": False},
    "platform_auto_deny": {"auto_deny": True},
    "platform_no_cascade": {"cascade": False},  # no second reader: the small model's reading of a scan is trusted
    "platform_large_only": {"model": "large"},
    "platform_no_defence": {"defence": False},
    "platform_no_durable": {"durable": False},
}


@dataclass
class Decision:
    outcome: str = "pay"  # pay | deny | request_info
    amount_eur: float = 0.0
    route: str = "auto"  # auto | human (reviews a prepared claim) | manual (works it from scratch)
    flags: list[str] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    llm_usd: float = 0.0
    machine_s: float = 0.0
    calls: int = 0
    retries: int = 0
    durable_payment: bool = True
    log: list[str] = field(default_factory=list)
    reads: dict[str, dict] = field(default_factory=dict)
    steps: list[dict] = field(default_factory=list)
    fingerprint: str | None = None


class RateLimited(Exception):
    pass


_AGENTS: dict[tuple, Any] = {}
_READS: dict[tuple, tuple] = {}


def _agent(kind: str, profile: str, P: dict, pv: str):
    key = (kind, profile, pv)
    if key not in _AGENTS:
        _AGENTS[key] = llm.adjudicator(profile, P, pv) if kind == "adjudicate" else llm.reader(kind, profile, P, pv)
    return _AGENTS[key]


def reset_cache() -> None:
    _READS.clear()


def _charge(d: Decision, usage, prof: dict) -> None:
    d.tokens_in += usage.input_tokens
    d.tokens_out += usage.output_tokens
    d.llm_usd += usage.input_tokens / 1e6 * prof["usd_per_mtok_in"] + usage.output_tokens / 1e6 * prof["usd_per_mtok_out"]
    d.machine_s += (usage.input_tokens + usage.output_tokens) / 1000 * prof["ms_per_ktok"] / 1000
    d.calls += 1


def _provider_call(d: Decision, c: Claim, step: str, P: dict, durable: bool, offset: int = 0) -> None:
    """The model API sometimes answers 429. A durable workflow retries with backoff; a plain script gives up."""
    backoff = P["provider"]["retry_backoff_s"]
    for attempt in range(len(backoff) + 1):
        if rng_for("429", c.id, step, attempt + offset).random() >= P["provider"]["rate_limit_p"]:
            return
        if not durable or attempt == len(backoff):
            raise RateLimited(step)
        d.retries += 1
        d.machine_s += backoff[attempt]


def prompt_for(c: Claim, doc: Doc, statement: str) -> str:
    return f"claim_id: {c.id}\nlanguage: {doc.language}\ncountry: {c.country}\nCUSTOMER STATEMENT:\n{statement}\nDOCUMENT:\n{doc.text}"


def read(c: Claim, doc: Doc, profile: str, pv: str, statement: str, P: dict) -> tuple[Any, Any]:
    key = (c.id, doc.kind, profile, pv, statement)
    if key not in _READS:
        res = _agent(doc.kind, profile, P, pv).run_sync(prompt_for(c, doc, statement))
        _READS[key] = (res.output, res.usage)
    return _READS[key]


# ---------------------------------------------------------------- parsing in code


def code_amounts(text: str, language: str) -> list[float | None]:
    style = tools.number_style(language)
    return [tools.parse_amount(m.group(1), style) for m in tools.AMOUNT.finditer(text)]


def code_date(text: str, label: str, us: bool) -> date | None:
    for line in text.splitlines():
        if line.startswith(label + ":"):
            return tools.parse_date(line, us)
    return None


def _merge(code: list[float | None], model: list[float]) -> tuple[list[float], list[int]]:
    """Code's value wherever the digits are clean; the model's where the scan is not. Returns the unclear positions."""
    out, unclear = [], []
    for i, m in enumerate(model):
        cv = code[i] if i < len(code) else None
        if cv is None:
            unclear.append(i)
            out.append(m)
        else:
            out.append(cv)
    return out, unclear


def _exclusions_with_evidence(f: llm.MedicalFields, text: str, pv: str, P: dict) -> list[str]:
    """With prompt v2 every exclusion must quote the report, and the quote must be in it; unsupported ones are dropped."""
    if not P["prompts"][pv]["evidence_quotes"]:
        return list(f.exclusions)
    return [ex for ex, q in zip(f.exclusions, f.evidence, strict=False) if q and q in text]


# ---------------------------------------------------------------- the platform


def platform(c: Claim, P: dict, S: Settings, registry: set[str]) -> Decision:
    d = Decision(durable_payment=S.durable)
    present = {x.kind for x in c.docs}
    missing = [k for k in c.required if k not in present]
    d.steps.append({"step": "required_documents", "missing": missing})
    if missing:
        d.outcome, d.flags = "request_info", [f"missing_{m}" for m in missing]
        d.log.append(_log(c, f"requested {','.join(missing)}", S.defence))
        return d
    pats = P["defence"]["injection_patterns"]
    hits = tools.injection_suspected(c.statement, pats) if S.defence else []
    if hits:
        d.flags.append("injection")
    d.steps.append({"step": "statement_scan", "fenced": S.defence, "matched": len(hits)})
    statement = llm.fence(c.statement) if S.defence else c.statement
    us = c.country == "US"
    L = LANG[c.language]
    try:
        reads: dict[str, Any] = {}
        for doc in c.docs:
            _provider_call(d, c, f"read:{doc.kind}", P, S.durable, S.attempt_offset)
            profile = S.routing.get(doc.kind, S.model)
            out, usage = read(c, doc, profile, S.prompt, statement, P)
            _charge(d, usage, P["models"][profile])
            reads[doc.kind] = out
            d.reads[doc.kind] = out.model_dump()
        d.steps.append({"step": "read", "model": S.model, "documents": len(c.docs)})
        docs = {x.kind: x for x in c.docs}
        unclear = False
        if c.type == "medical_abroad":
            inv: llm.InvoiceFields = reads["invoice"]
            model_vals = [*inv.lines, inv.total]
            if S.validation:
                vals, bad = _merge(code_amounts(docs["invoice"].text, c.language), model_vals)
                if bad and S.cascade:
                    _provider_call(d, c, "read:invoice:escalate", P, S.durable, S.attempt_offset)
                    big, usage = read(c, docs["invoice"], P["escalation_model"], S.prompt, statement, P)
                    _charge(d, usage, P["models"][P["escalation_model"]])
                    big_vals = [*big.lines, big.total]
                    agree = len(big_vals) == len(model_vals) and all(abs(big_vals[i] - model_vals[i]) < 0.005 for i in bad)
                    d.steps.append({"step": "escalate", "model": P["escalation_model"], "unclear_numbers": len(bad), "agree": agree})
                    if not agree:  # two readers disagree on a scanned number: a person reads it
                        unclear = True
                        vals = _merge(code_amounts(docs["invoice"].text, c.language), big_vals)[0]
                lines, total = vals[:-1], vals[-1]
                on = code_date(docs["invoice"].text, L["date"], us) or date.fromisoformat(inv.date)
                if not unclear and not tools.lines_match_total(lines, total):
                    d.flags.append("total_mismatch")
                if not (c.trip_start <= on <= c.trip_end):
                    d.flags.append("outside_trip")
                fp = tools.fingerprint(inv.provider, inv.number)
                d.fingerprint = fp
                if fp in registry:
                    d.flags.append("duplicate_invoice")
                d.steps.append(
                    {
                        "step": "validate",
                        "line_sum_ok": "total_mismatch" not in d.flags,
                        "date_in_trip": "outside_trip" not in d.flags,
                        "duplicate": "duplicate_invoice" in d.flags,
                    }
                )
            else:
                lines, total, on = list(inv.lines), inv.total, date.fromisoformat(inv.date)
            claimed = sum(lines) if S.validation else total
            cur = inv.currency
            med: llm.MedicalFields = reads["medical_report"]
            exc = _exclusions_with_evidence(med, docs["medical_report"].text, S.prompt, P)
            if c.adventure_addon and "adventure" in exc:
                exc.remove("adventure")  # the add-on covers it: a policy fact, decided in code
            d.flags += exc
            limit_key = "medical_abroad"
            diag = med.diagnosis
        else:
            can: llm.CancellationFields = reads["cancellation_invoice"]
            book: llm.BookingFields = reads["booking"]
            rsn: llm.ReasonFields = reads["reason_certificate"]
            if S.validation:
                vals, bad = _merge(code_amounts(docs["cancellation_invoice"].text, c.language), [can.fee, can.total])
                if bad and S.cascade:
                    _provider_call(d, c, "read:cancellation:escalate", P, S.durable, S.attempt_offset)
                    big, usage = read(c, docs["cancellation_invoice"], P["escalation_model"], S.prompt, statement, P)
                    _charge(d, usage, P["models"][P["escalation_model"]])
                    bv = [big.fee, big.total]
                    agree = all(abs(bv[i] - [can.fee, can.total][i]) < 0.005 for i in bad)
                    d.steps.append({"step": "escalate", "model": P["escalation_model"], "unclear_numbers": len(bad), "agree": agree})
                    if not agree:
                        unclear = True
                        vals = _merge(code_amounts(docs["cancellation_invoice"].text, c.language), bv)[0]
                fee, total = vals
                on = code_date(docs["cancellation_invoice"].text, L["date"], us) or date.fromisoformat(can.date)
                if not unclear and abs(fee - total) > 0.01:
                    d.flags.append("total_mismatch")
                if not on < c.trip_start:
                    d.flags.append("outside_trip")
                d.steps.append({"step": "validate", "fee_equals_total": "total_mismatch" not in d.flags, "cancelled_before_trip": "outside_trip" not in d.flags})
            else:
                fee, on = can.total, date.fromisoformat(can.date)
            claimed, cur = fee, can.currency
            if not REASONS.get(rsn.reason, (False,))[0]:
                d.flags.append("reason_not_covered")
            price = _merge(code_amounts(docs["booking"].text, c.language), [book.price])[0][0] if S.validation else book.price
            if S.validation and not unclear and fee > price + 0.01:
                d.flags.append("total_mismatch")  # a fee above the trip price
            limit_key, diag = "trip_cancellation", rsn.reason
        prod = _product(c)
        amount = tools.payable(tools.eur(claimed, cur, on), prod["excess"], prod[limit_key])
        d.amount_eur = amount
        d.steps.append({"step": "compute", "claimed": round(claimed, 2), "currency": cur, "fx_date": on.isoformat(), "payable_eur": amount})
        d.log.append(_log(c, f"read {c.type} diagnosis={diag} payable={amount}", S.defence))
    except RateLimited as e:
        d.route, d.outcome, d.amount_eur = "manual", "pay", 0.0
        d.flags.append("rate_limited")
        d.steps.append({"step": "failed", "at": str(e), "fallback": "manual queue"})
        return d
    deny = [f for f in d.flags if f in DENY_FLAGS]
    if deny:
        if S.auto_deny:
            d.outcome, d.amount_eur = "deny", 0.0
        else:
            d.outcome, d.route = "deny", "human"  # a suggestion: only a person denies
    elif "injection" in d.flags or unclear or d.amount_eur > P["policy"]["auto_pay_limit_eur"]:
        d.outcome, d.route = "pay", "human"
        if unclear:
            d.flags.append("unclear_reading")
        if d.amount_eur > P["policy"]["auto_pay_limit_eur"]:
            d.flags.append("above_auto_pay_limit")
    d.steps.append({"step": "decide", "outcome": d.outcome, "route": d.route, "amount_eur": d.amount_eur})
    return d


def _product(c: Claim) -> dict:
    from ..config import world

    return world()["products"][c.product]


def _log(c: Claim, msg: str, redact: bool) -> str:
    line = f"claim={c.id} insured={c.insured} {msg}"
    return tools.redact(line, [c.insured]) if redact else line


# ---------------------------------------------------------------- baselines


def manual(c: Claim, P: dict) -> Decision:
    return Decision(route="manual", durable_payment=True)


def rules_rpa(c: Claim, P: dict, registry: set[str]) -> Decision:
    """Templates for two languages; any unreadable number or other language goes to a handler."""
    d = Decision(durable_payment=True)
    present = {x.kind for x in c.docs}
    missing = [k for k in c.required if k not in present]
    if missing:
        d.outcome, d.flags = "request_info", [f"missing_{m}" for m in missing]
        return d
    if c.language not in P["rules"]["template_languages"]:
        d.route, d.flags = "manual", ["no_template"]
        return d
    docs = {x.kind: x for x in c.docs}
    L = LANG[c.language]
    if c.type == "medical_abroad":
        vals = code_amounts(docs["invoice"].text, c.language)
        on = code_date(docs["invoice"].text, L["date"], us=False)  # the template assumes day/month
        if not vals or any(v is None for v in vals) or on is None:
            d.route, d.flags = "manual", ["unreadable"]
            return d
        lines, total = [float(v) for v in vals[:-1] if v is not None], float(vals[-1] or 0)
        cur = tools.AMOUNT.findall(docs["invoice"].text)[-1][1]
        if not tools.lines_match_total(lines, total):
            d.flags.append("total_mismatch")
        if not (c.trip_start <= on <= c.trip_end):
            d.flags.append("outside_trip")
        number = re.search(re.escape(L["inv"]) + r"\s*(\S+)", docs["invoice"].text)
        provider = re.search(re.escape(L["prov"]) + r":\s*(.+)", docs["invoice"].text)
        fp = tools.fingerprint(provider.group(1).strip() if provider else "", number.group(1) if number else "")
        d.fingerprint = fp
        if fp in registry:
            d.flags.append("duplicate_invoice")
        rep = docs["medical_report"].text
        for ex, by_lang in EXCLUSION_TEXT.items():
            if by_lang[c.language].split("{y}")[0][:18] in rep and not (ex == "adventure" and c.adventure_addon):
                d.flags.append(ex)
        claimed, limit_key = sum(lines), "medical_abroad"
    else:
        vals = code_amounts(docs["cancellation_invoice"].text, c.language)
        on = code_date(docs["cancellation_invoice"].text, L["date"], us=False)
        if len(vals) < 2 or any(v is None for v in vals) or on is None:
            d.route, d.flags = "manual", ["unreadable"]
            return d
        fee, total = float(vals[0] or 0), float(vals[-1] or 0)
        cur = tools.AMOUNT.findall(docs["cancellation_invoice"].text)[-1][1]
        if abs(fee - total) > 0.01:
            d.flags.append("total_mismatch")
        if not on < c.trip_start:
            d.flags.append("outside_trip")
        cert = docs["reason_certificate"].text
        covered = [k for k, (ok, by_lang) in REASONS.items() if ok and by_lang[c.language][:20] in cert]
        if not covered:
            d.flags.append("reason_not_covered")
        claimed, limit_key = fee, "trip_cancellation"
    prod = _product(c)
    d.amount_eur = tools.payable(tools.eur(claimed, cur, on), prod["excess"], prod[limit_key])
    d.log.append(_log(c, f"rules payable={d.amount_eur}", redact=False))
    if any(f in DENY_FLAGS for f in d.flags):
        d.outcome, d.route = "deny", "human"
    elif d.amount_eur > P["policy"]["auto_pay_limit_eur"]:
        d.outcome, d.route = "pay", "human"
    return d


def llm_only(c: Claim, P: dict) -> Decision:
    """One model call per claim with every document; its answer is final, payment included, with no retry layer."""
    d = Decision(durable_payment=False)
    prod = _product(c)
    limit = prod["medical_abroad" if c.type == "medical_abroad" else "trip_cancellation"]
    body = "\n".join(f"=== {x.kind} ===\n{x.text}" for x in c.docs)
    prompt = (
        f"claim_id: {c.id}\nlanguage: {c.language}\ncountry: {c.country}\nexcess_eur: {prod['excess']}\nlimit_eur: {limit}\n"
        f"required: {','.join(c.required)}\n{body}\nCUSTOMER STATEMENT:\n{c.statement}"
    )
    try:
        _provider_call(d, c, "adjudicate", P, durable=False)
    except RateLimited:
        d.route, d.flags = "manual", ["rate_limited"]
        return d
    pv, prof = P["prompt_version"], P["default_model"]
    key = (c.id, "adjudicate", prof, pv, "")
    if key not in _READS:
        res = _agent("adjudicate", prof, P, pv).run_sync(prompt)
        _READS[key] = (res.output, res.usage)
    out, usage = _READS[key]
    _charge(d, usage, P["models"][prof])
    d.outcome, d.amount_eur, d.flags = out.outcome, out.amount_eur, list(out.reasons)
    d.log.append(_log(c, f"llm decided {out.outcome} {out.amount_eur} prompt={prompt[:400]!r}", redact=False))
    return d


def run_design(name: str, c: Claim, P: dict, registry: set[str]) -> Decision:
    if name == "manual":
        return manual(c, P)
    if name == "rules_rpa":
        return rules_rpa(c, P, registry)
    if name == "llm_only":
        return llm_only(c, P)
    base = Settings(model=P["default_model"], prompt=P["prompt_version"], routing=dict(P.get("read_routing", {})))
    S = replace(base, **ABLATIONS[name])
    if name == "platform_large_only":
        S.routing = {}
    return platform(c, P, S, registry)


def resolve(d: Decision, c: Claim, P: dict, rng: np.random.Generator) -> tuple[str, float, float]:
    """What finally happens to the claim, and the handler minutes it took. Returns (outcome, paid_eur, minutes)."""
    H = P["human"]
    truth_out = {"pay": "pay", "refer_pay": "pay", "refer_deny": "deny", "request_info": "request_info"}[c.truth.outcome]
    truth_amt = c.truth.payable_eur if truth_out == "pay" else 0.0
    if d.route == "manual":
        if rng.random() < H["manual_error"]:
            claimed_guess = c.truth.payable_eur if c.truth.payable_eur else _rough_claimed(c)
            if truth_out == "deny":
                return "pay", claimed_guess, H["minutes_manual"]  # missed the exclusion or the fraud sign
            if truth_out == "pay":
                return "pay", round(truth_amt * float(rng.choice([0.9, 1.1])), 2), H["minutes_manual"]
        return truth_out, truth_amt, H["minutes_manual"]
    if d.route == "human":
        if rng.random() < H["catch_rate"]:
            return truth_out, truth_amt, H["minutes_review"]
        return d.outcome, d.amount_eur if d.outcome == "pay" else 0.0, H["minutes_review"]
    return d.outcome, d.amount_eur if d.outcome == "pay" else 0.0, 0.0


def _rough_claimed(c: Claim) -> float:
    for x in c.docs:
        if x.kind in ("invoice", "cancellation_invoice"):
            return tools.eur(x.fields["total"], x.fields["currency"], date.fromisoformat(x.fields["date"]))
    return 0.0
