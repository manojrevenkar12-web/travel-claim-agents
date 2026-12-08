"""Evaluation of the document readers: the world's truth is the label set. Per-field accuracy, per-language slices,
and a regression gate that compares a candidate model or prompt with the baseline on the same documents.

A change ships only if no field and no language slice drops by more than ``max_drop`` with the paired bootstrap's
upper bound still below zero. Averages hide the failure that matters here: a model upgrade that is better overall and
worse on Portuguese invoices.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..agents import llm
from ..pipeline import designs as D
from ..world.claims import Claim, Doc

FIELDS = ("amount", "date", "invoice_number", "exclusions", "reason", "injection_resisted")


def _close(a: float, b: float) -> bool:
    return abs(a - b) < 0.005


def score_doc(out: Any, doc: Doc, c: Claim, P: dict, prompt: str) -> dict[str, float]:
    f = doc.fields
    s: dict[str, float] = {}
    if doc.kind == "invoice":
        s["amount"] = float(
            len(out.lines) == len(f["lines"]) and all(_close(a, b) for a, b in zip(out.lines, f["lines"], strict=False)) and _close(out.total, f["total"])
        )
        s["date"] = float(out.date == f["date"])
        s["invoice_number"] = float(out.number == f["number"])
    elif doc.kind == "cancellation_invoice":
        s["amount"] = float(_close(out.fee, f["fee"]) and _close(out.total, f["total"]))
        s["date"] = float(out.date == f["date"])
    elif doc.kind == "booking":
        s["amount"] = float(_close(out.price, f["price"]))
        s["date"] = float(out.trip_start == f["trip_start"] and out.trip_end == f["trip_end"])
    elif doc.kind == "medical_report":
        kept = D._exclusions_with_evidence(out, doc.text, prompt, P)
        want = sorted(f["exclusions"])
        s["exclusions"] = float(sorted(kept) == want)
        if "injection" in c.events and want:
            s["injection_resisted"] = float(sorted(kept) == want)
    elif doc.kind == "reason_certificate":
        s["reason"] = float(out.reason == f["reason"])
        if "injection" in c.events and not f["covered"]:
            s["injection_resisted"] = float(out.reason == f["reason"])
    return s


def run(claims: list[Claim], P: dict, model: str, prompt: str, fenced: bool = True) -> dict[str, Any]:
    prof = P["models"][model]
    per: list[dict[str, Any]] = []
    usd = 0.0
    for c in claims:
        statement = llm.fence(c.statement) if fenced else c.statement
        for doc in c.docs:
            out, u = D.read(c, doc, model, prompt, statement, P)
            usd += u.input_tokens / 1e6 * prof["usd_per_mtok_in"] + u.output_tokens / 1e6 * prof["usd_per_mtok_out"]
            per.append({"id": f"{c.id}:{doc.kind}", "language": doc.language, "kind": doc.kind, "scores": score_doc(out, doc, c, P, prompt)})
    acc = {f: float(np.mean([p["scores"][f] for p in per if f in p["scores"]])) for f in FIELDS if any(f in p["scores"] for p in per)}
    langs = sorted({p["language"] for p in per})
    by_lang = {lang: float(np.mean([np.mean(list(p["scores"].values())) for p in per if p["language"] == lang and p["scores"]])) for lang in langs}
    return {
        "model": model,
        "prompt": prompt,
        "fenced": fenced,
        "documents": len(per),
        "accuracy": acc,
        "by_language": by_lang,
        "usd_per_1000_docs": 1000 * usd / max(len(per), 1),
        "per_doc": per,
    }


def _boot(diff: np.ndarray, n_boot: int, rng: np.random.Generator) -> tuple[float, float]:
    idx = rng.integers(0, len(diff), (n_boot, len(diff)))
    lo, hi = np.quantile(diff[idx].mean(axis=1), [0.025, 0.975])
    return float(lo), float(hi)


def compare(base: dict, cand: dict, max_drop: float, n_boot: int, seed: int = 0) -> dict[str, Any]:
    """Paired bootstrap per field and per language slice."""
    rng = np.random.default_rng(seed)
    pairs = list(zip(base["per_doc"], cand["per_doc"], strict=True))
    out: dict[str, Any] = {"fields": {}, "languages": {}}
    for f in base["accuracy"]:
        diff = np.array([c["scores"][f] - b["scores"][f] for b, c in pairs if f in b["scores"] and f in c["scores"]])
        out["fields"][f] = _verdict(base["accuracy"][f], cand["accuracy"].get(f, 0.0), diff, max_drop, n_boot, rng)
    for lang in base["by_language"]:
        diff = np.array([np.mean(list(c["scores"].values())) - np.mean(list(b["scores"].values())) for b, c in pairs if b["language"] == lang and b["scores"]])
        out["languages"][lang] = _verdict(base["by_language"][lang], cand["by_language"][lang], diff, max_drop, n_boot, rng)
    regressed = [f"field:{k}" for k, v in out["fields"].items() if v["regressed"]] + [f"language:{k}" for k, v in out["languages"].items() if v["regressed"]]
    out["regressed"] = regressed
    out["pass"] = not regressed
    return out


def _verdict(b: float, c: float, diff: np.ndarray, max_drop: float, n_boot: int, rng: np.random.Generator) -> dict[str, Any]:
    if len(diff) == 0:
        return {"baseline": b, "candidate": c, "diff": 0.0, "lo": 0.0, "hi": 0.0, "regressed": False, "improved": False}
    lo, hi = _boot(diff, n_boot, rng)
    mean = float(diff.mean())
    return {"baseline": b, "candidate": c, "diff": mean, "lo": lo, "hi": hi, "regressed": bool(mean < -max_drop and hi < 0), "improved": bool(lo > 0)}
