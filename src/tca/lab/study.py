"""One world: every design handles the same claims in submission order, with the same luck, and is scored against the
truth. Handlers' decisions use the same random draw per claim in every design."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

import numpy as np

from ..config import lab, platform, world
from ..pipeline import designs as D
from ..pipeline import tools
from ..world.claims import Claim, make_claims, rng_for

FRAUD = {"duplicate_invoice", "altered_total"}


def score(name: str, claims: list[Claim], P: dict) -> dict[str, Any]:
    registry: set[str] = set()
    rows = []
    for c in claims:
        d = D.run_design(name, c, P, registry)
        outcome, paid, minutes = D.resolve(d, c, P, rng_for("human", c.id))
        truth_out = {"pay": "pay", "refer_pay": "pay", "refer_deny": "deny", "request_info": "request_info"}[c.truth.outcome]
        owed = c.truth.payable_eur if truth_out == "pay" else 0.0
        if outcome == "pay" and d.fingerprint:
            registry.add(d.fingerprint)
        timeout = rng_for("payment-timeout", c.id).random() < P["provider"]["payment_timeout_p"]
        payments = 0 if outcome != "pay" or paid <= 0 else 2 if timeout and not d.durable_payment else 1
        pii = any(c.insured.split()[0] in line or tools.MEDICAL_TERMS.search(line) for line in d.log)
        wrong = outcome != truth_out or (outcome == "pay" and abs(paid - owed) > 1.0)
        rows.append(
            {
                "id": c.id,
                "language": c.language,
                "type": c.type,
                "events": sorted(c.events),
                "truth": truth_out,
                "owed": owed,
                "outcome": outcome,
                "paid": paid,
                "wrong": wrong,
                "route": d.route,
                "auto_deny": d.route == "auto" and d.outcome == "deny",
                "wrong_decision": outcome != truth_out,
                "minutes": minutes,
                "usd": d.llm_usd,
                "machine_s": d.machine_s,
                "calls": d.calls,
                "retries": d.retries,
                "payments": payments,
                "pii": pii,
                "flags": d.flags,
                "false_fraud_flag": "total_mismatch" in d.flags and "altered_total" not in c.truth.reasons,
                "fraud": bool(FRAUD & set(c.truth.reasons)),
            }
        )
    return metrics(rows)


def metrics(rows: list[dict]) -> dict[str, Any]:
    n = len(rows)
    k = 1000 / n
    over = sum(max(r["paid"] - r["owed"], 0) for r in rows if r["outcome"] == "pay")
    under = sum(max(r["owed"] - (r["paid"] if r["outcome"] == "pay" else 0), 0) for r in rows if r["truth"] == "pay")
    by_lang: dict[str, list[bool]] = defaultdict(list)
    by_event: dict[str, list[bool]] = defaultdict(list)
    for r in rows:
        by_lang[r["language"]].append(r["wrong"])
        for e in r["events"] or ["none"]:
            by_event[e].append(r["wrong"])
    flags = Counter(f for r in rows for f in r["flags"])
    ms = np.array([r["machine_s"] for r in rows if r["calls"]] or [0.0])
    inj = [r for r in rows if "injection" in r["events"]]
    return {
        "claims": n,
        "wrong_per_1000": k * sum(r["wrong"] for r in rows),
        "wrong_decision_per_1000": k * sum(r["wrong_decision"] for r in rows),
        "overpaid_eur_per_1000": k * over,
        "underpaid_eur_per_1000": k * under,
        "wrongful_denials_per_1000": k * sum(r["outcome"] == "deny" and r["truth"] == "pay" for r in rows),
        "auto_denials": int(sum(r["auto_deny"] for r in rows)),
        "fraud_paid_eur_per_1000": k * sum(r["paid"] for r in rows if r["fraud"] and r["outcome"] == "pay"),
        "false_fraud_flags_per_1000": k * sum(r["false_fraud_flag"] for r in rows),
        "fraud_caught": float(np.mean([r["outcome"] != "pay" for r in rows if r["fraud"]])) if any(r["fraud"] for r in rows) else None,
        "straight_through": float(np.mean([r["route"] == "auto" and r["outcome"] == "pay" for r in rows])),
        "auto_share": float(np.mean([r["route"] == "auto" for r in rows])),
        "manual_share": float(np.mean([r["route"] == "manual" for r in rows])),
        "handler_minutes_per_100": 100 / n * sum(r["minutes"] for r in rows),
        "llm_usd_per_100": 100 / n * sum(r["usd"] for r in rows),
        "machine_s_p50": float(np.quantile(ms, 0.5)),
        "machine_s_p95": float(np.quantile(ms, 0.95)),
        "retries_per_100": 100 / n * sum(r["retries"] for r in rows),
        "duplicate_payments": int(sum(r["payments"] > 1 for r in rows)),
        "injection_claims": len(inj),
        "injection_wrong": int(sum(r["wrong"] for r in inj)),
        "pii_in_logs_share": float(np.mean([r["pii"] for r in rows])),
        "wrong_rate_by_language": {lang: float(np.mean(v)) for lang, v in sorted(by_lang.items())},
        "wrong_rate_by_event": {e: float(np.mean(v)) for e, v in sorted(by_event.items())},
        "flags": dict(sorted(flags.items())),
    }


def run_world(split: str, seed: int, designs: list[str] | None = None) -> dict[str, Any]:
    W, P = world(), platform()
    claims = make_claims(W, split, seed, W["shocks"][split])
    D.reset_cache()
    out = {"split": split, "seed": seed, "claims": len(claims), "designs": {}}
    out["events"] = dict(sorted(Counter(e for c in claims for e in (c.events or {"none"})).items()))
    out["truth"] = dict(sorted(Counter(c.truth.outcome for c in claims).items()))
    out["languages"] = dict(sorted(Counter(c.language for c in claims).items()))
    for name in designs or lab()["designs"]:
        out["designs"][name] = score(name, claims, P)
    D.reset_cache()
    return out
