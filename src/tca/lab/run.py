"""Dev study, the locked held-out run, reader evals and the example claims shown in the console.

The README is generated from results/. Worlds run in parallel processes; every number is seeded, so the dev summary
hash reproduces on any machine (CI checks it).
"""

from __future__ import annotations

import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import date
from typing import Any

import numpy as np

from ..config import RESULTS, ROOT, lab, platform, world
from ..evals import regression
from ..pipeline import designs as D
from ..world.claims import make_claims
from .study import run_world

KEYS = (
    "wrong_per_1000",
    "wrong_decision_per_1000",
    "overpaid_eur_per_1000",
    "underpaid_eur_per_1000",
    "wrongful_denials_per_1000",
    "fraud_paid_eur_per_1000",
    "false_fraud_flags_per_1000",
    "straight_through",
    "auto_share",
    "manual_share",
    "handler_minutes_per_100",
    "llm_usd_per_100",
    "machine_s_p50",
    "machine_s_p95",
    "retries_per_100",
    "pii_in_logs_share",
)
COUNTS = ("auto_denials", "duplicate_payments", "injection_claims", "injection_wrong")
EVAL_RUNS = {
    "small_v1": ("small", "v1", True),
    "small_v2": ("small", "v2", True),
    "small_next_v2": ("small_next", "v2", True),
    "large_v2": ("large", "v2", True),
    "small_v2_unfenced": ("small", "v2", False),
}
GATES = {"v1_to_v2": ("small_v1", "small_v2"), "small_to_small_next": ("small_v2", "small_next_v2"), "small_to_large": ("small_v2", "large_v2")}


def _r(x: Any, d: int = 6) -> Any:
    if isinstance(x, float):
        return round(x, d)
    if isinstance(x, dict):
        return {k: _r(v, d) for k, v in x.items()}
    if isinstance(x, list):
        return [_r(v, d) for v in x]
    return x


def _hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16]


def summarise(worlds: list[dict]) -> dict[str, Any]:
    out: dict[str, Any] = {"designs": {}}
    for d in worlds[0]["designs"]:
        rows = [w["designs"][d] for w in worlds]
        s: dict[str, Any] = {k: float(np.mean([r[k] for r in rows])) for k in KEYS}
        s.update({k: int(sum(r[k] for r in rows)) for k in COUNTS})
        caught = [r["fraud_caught"] for r in rows if r["fraud_caught"] is not None]
        s["fraud_caught"] = float(np.mean(caught)) if caught else None
        for key in ("wrong_rate_by_language", "wrong_rate_by_event"):
            ks = sorted({k for r in rows for k in r[key]})
            s[key] = {k: float(np.mean([r[key][k] for r in rows if k in r[key]])) for k in ks}
        s["flags"] = {f: int(sum(r["flags"].get(f, 0) for r in rows)) for f in sorted({f for r in rows for f in r["flags"]})}
        out["designs"][d] = s
    out["claims"] = int(sum(w["claims"] for w in worlds))
    for key in ("events", "truth", "languages"):
        out[key] = {e: int(sum(w[key].get(e, 0) for w in worlds)) for e in sorted({e for w in worlds for e in w[key]})}
    p, m = out["designs"]["platform"], out["designs"]["manual"]
    out["minutes_saved_share"] = 1 - p["handler_minutes_per_100"] / m["handler_minutes_per_100"]
    out["wrong_reduction_vs_rules"] = 1 - p["wrong_per_1000"] / out["designs"]["rules_rpa"]["wrong_per_1000"]
    return out


def evals(split: str, seed: int) -> dict[str, Any]:
    """Reader evaluation on the same documents: prompt versions, model sizes and a model upgrade, plus the gates."""
    W, P, L = world(), platform(), lab()
    claims = make_claims(W, split, seed, W["shocks"][split])[: L["eval_claims"]]
    D.reset_cache()
    runs = {name: regression.run(claims, P, *spec) for name, spec in EVAL_RUNS.items()}
    D.reset_cache()
    g = L["regression"]
    gates = {k: regression.compare(runs[a], runs[b], g["max_drop"], L["bootstrap"]) for k, (a, b) in GATES.items()}
    return {"runs": {k: {kk: vv for kk, vv in v.items() if kk != "per_doc"} for k, v in runs.items()}, "gates": gates}


def examples(seed: int = 1) -> list[dict]:
    """A dozen claims for the console and the service demo, one per kind of case, run through the platform."""
    W, P = world(), platform()
    claims = make_claims(W, "dev", seed)
    want = [
        "injection",
        "altered_total",
        "duplicate_invoice",
        "preexisting",
        "adventure",
        "reason_not_covered",
        "outside_trip",
        "missing_document",
        "low_quality_scan",
        "high_value",
    ]
    picked: list = []
    for e in want:
        for c in claims:
            if e in c.events and c not in picked:
                picked.append(c)
                break
    for c in claims:
        if len(picked) >= 14:
            break
        if not c.events and c not in picked and c.language not in {x.language for x in picked[-2:]}:
            picked.append(c)
    registry: set[str] = set()
    out = []
    for c in picked:
        d = D.run_design("platform", c, P, registry)
        out.append(
            {
                "claim_id": c.id,
                "type": c.type,
                "product": c.product,
                "country": c.country,
                "language": c.language,
                "currency": c.currency,
                "trip": [c.trip_start.isoformat(), c.trip_end.isoformat()],
                "events": sorted(c.events),
                "statement": c.statement,
                "documents": [{"kind": x.kind, "language": x.language, "text": x.text} for x in c.docs],
                "decision": {k: v for k, v in asdict(d).items() if k not in ("log",)},
                "truth": asdict(c.truth),
            }
        )
    D.reset_cache()
    return out


def _world(args: tuple[str, int]) -> dict:
    return run_world(*args)


def _run(split: str) -> tuple[list[int], list[dict]]:
    seeds = lab()["seeds"][split]
    with ProcessPoolExecutor(max_workers=len(seeds)) as ex:
        worlds = list(ex.map(_world, [(split, s) for s in seeds]))
    return seeds, worlds


def run_dev() -> dict:
    seeds, worlds = _run("dev")
    out = _r({"split": "dev", "seeds": seeds, "summary": summarise(worlds), "evals": evals("dev", seeds[0]), "worlds": worlds})
    out["hash"] = _hash(out["summary"])
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "dev.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    (RESULTS / "examples.json").write_text(json.dumps(_r(examples()), indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    return out


def metric(s: dict, ref: str) -> float:
    parts = ref.split(".")
    cur: Any = s["designs"] if parts[0] in s["designs"] else s
    for p in parts:
        cur = cur[p]
    return float(cur)


def check(s: dict, c: dict) -> tuple[bool, float]:
    a = metric(s, c["metric"])
    if "ratio_to" in c:
        b = metric(s, c["ratio_to"])
        v = a / b if b else float("inf")
    elif "minus" in c:
        v = a - metric(s, c["minus"])
    else:
        v = a
    ok = (v >= c["min"] if "min" in c else True) and (v <= c["max"] if "max" in c else True)
    return bool(ok), float(v)


def run_heldout(force: str | None = None) -> dict:
    lock = RESULTS / "heldout.lock"
    if lock.exists() and not force:
        print("Held-out already ran. Pass --force with a reason; it is logged.", file=sys.stderr)
        raise SystemExit(2)
    claims = json.loads((ROOT / "configs" / "claims.json").read_text())
    seeds, worlds = _run("heldout")
    summary = _r(summarise(worlds))
    summary["evals"] = _r(evals("heldout", seeds[0]))
    checked = []
    for c in claims["claims"]:
        ok, v = check(summary, c)
        checked.append({**c, "held": ok, "value": round(v, 6)})
    out = _r({"split": "heldout", "seeds": seeds, "summary": summary, "claims": checked, "worlds": worlds, "claims_hash": _hash(claims)})
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "heldout.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    lock.write_text(f"{date.today().isoformat()} claims {out['claims_hash']}\n")
    log = ROOT / "docs" / "HELDOUT_LOG.md"
    held = sum(c["held"] for c in checked)
    note = f"\n- {date.today().isoformat()}: held-out run, claims {out['claims_hash']}, {held}/{len(checked)} held" + (f" (forced: {force})" if force else "")
    head = "# Held-out log\n\nEvery run of the held-out seeds, newest last. A second run needs `--force` and a reason.\n"
    log.write_text((log.read_text() if log.exists() else head) + note + "\n")
    return out
