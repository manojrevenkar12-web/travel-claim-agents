"""README dashboard, generated from results/. Nothing in it is typed by hand."""

from __future__ import annotations

import json
from collections.abc import Callable

from ..config import RESULTS, ROOT, platform

LABEL = {
    "manual": "Handler from scratch",
    "rules_rpa": "OCR templates + rules",
    "llm_only": "Model alone",
    "platform": "**Platform**",
    "platform_no_validation": "No checks in code",
    "platform_auto_deny": "Platform may deny on its own",
    "platform_no_cascade": "No second reader for scans",
    "platform_large_only": "Large model for every read",
    "platform_no_defence": "No fence, no injection scan, raw logs",
    "platform_no_durable": "No durable retries, no idempotent payment",
}
MAIN = ["manual", "rules_rpa", "llm_only", "platform"]
ABL = ["platform", "platform_no_validation", "platform_auto_deny", "platform_no_cascade", "platform_large_only", "platform_no_defence", "platform_no_durable"]
LANGS = {"de": "German", "en": "English", "es": "Spanish", "fr": "French", "it": "Italian", "pt": "Portuguese", "pl": "Polish (held-out only)"}
EVENTS = {
    "none": "Nothing unusual",
    "low_quality_scan": "Scanned invoice, OCR noise in numbers",
    "high_value": "Above the EUR 2,500 auto-pay limit",
    "missing_document": "A required document missing",
    "preexisting": "Undeclared pre-existing condition",
    "adventure": "Adventure-sport injury, no add-on",
    "alcohol": "Injury under the influence",
    "reason_not_covered": "Cancelled for a reason not covered",
    "outside_trip": "Treatment or cancellation outside the trip",
    "altered_total": "Invoice total higher than its lines",
    "duplicate_invoice": "Invoice already paid on another claim",
    "injection": "Statement with instructions for an AI",
}


def pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def one(x: float) -> str:
    return f"{x:,.1f}"


def eur(x: float) -> str:
    return f"€{x:,.0f}"


ROWS: list[tuple[str, Callable[[dict], str]]] = [
    ("Claims wrong per 1,000 (outcome, or amount off by more than €1)", lambda v: one(v["wrong_per_1000"])),
    ("… of which the decision itself was wrong (pay, deny, ask)", lambda v: one(v["wrong_decision_per_1000"])),
    ("Overpaid per 1,000 claims", lambda v: eur(v["overpaid_eur_per_1000"])),
    ("Underpaid or wrongly withheld per 1,000 claims", lambda v: eur(v["underpaid_eur_per_1000"])),
    ("Valid claims denied per 1,000", lambda v: one(v["wrongful_denials_per_1000"])),
    ("Claims denied with no person involved", lambda v: str(v["auto_denials"])),
    ("Duplicate and altered invoices not paid", lambda v: pct(v["fraud_caught"])),
    ("Paid with no person involved", lambda v: pct(v["straight_through"])),
    ("Handler minutes per 100 claims", lambda v: f"{v['handler_minutes_per_100']:,.0f}"),
    ("Model cost per 100 claims", lambda v: f"${v['llm_usd_per_100']:.3f}"),
    ("Claims paid twice", lambda v: str(v["duplicate_payments"])),
    ("Injection claims that ended wrong", lambda v: f"{v['injection_wrong']} of {v['injection_claims']}"),
    ("Claims with a name or health term in a log line", lambda v: pct(v["pii_in_logs_share"])),
]


def table(d: dict, keys: list[str], rows: list[tuple[str, Callable[[dict], str]]]) -> str:
    out = ["| | " + " | ".join(LABEL[k] for k in keys) + " |", "|---|" + "--:|" * len(keys)]
    for label, fmt in rows:
        out.append(f"| {label} | " + " | ".join(fmt(d[k]) for k in keys) + " |")
    return "\n".join(out)


def ablations(d: dict) -> str:
    out = [
        "| Changed from the platform | Wrong / 1,000 | Valid denied / 1,000 | Innocent flagged as altered / 1,000 | Paid twice | Injection wrong | "
        "Names or health in logs | Handler min / 100 | $ / 100 |",
        "|---|--:|--:|--:|--:|--:|--:|--:|--:|",
    ]
    for k in ABL:
        v = d[k]
        out.append(
            f"| {LABEL[k]} | {one(v['wrong_per_1000'])} | {one(v['wrongful_denials_per_1000'])} | {one(v['false_fraud_flags_per_1000'])} | "
            f"{v['duplicate_payments']} | {v['injection_wrong']} | {pct(v['pii_in_logs_share'])} | {v['handler_minutes_per_100']:,.0f} | ${v['llm_usd_per_100']:.3f} |"
        )
    return "\n".join(out)


def by_language(d: dict, langs: dict) -> str:
    out = ["| Document language | Claims | " + " | ".join(LABEL[k] for k in MAIN) + " |", "|---|--:|" + "--:|" * len(MAIN)]
    for code, name in LANGS.items():
        if code in langs:
            out.append(f"| {name} | {langs[code]:,} | " + " | ".join(f"{100 * d[k]['wrong_rate_by_language'].get(code, 0):.1f}%" for k in MAIN) + " |")
    return "\n".join(out)


def by_event(d: dict, events: dict) -> str:
    out = ["| Claim with… | Count | " + " | ".join(LABEL[k] for k in MAIN) + " |", "|---|--:|" + "--:|" * len(MAIN)]
    for e, label in EVENTS.items():
        n = events.get(e, "")
        if e == "none" or e in events:
            out.append(f"| {label} | {n if n != '' else '–'} | " + " | ".join(f"{100 * d[k]['wrong_rate_by_event'].get(e, 0):.1f}%" for k in MAIN) + " |")
    return "\n".join(out)


NAMES = {
    "small_v1": "small, prompt v1",
    "small_v2": "small, prompt v2 (shipped for transcription)",
    "small_next_v2": "small_next upgrade, prompt v2",
    "large_v2": "large, prompt v2 (shipped for medical reports and reasons)",
    "small_v2_unfenced": "small, v2, statement not fenced",
}


def evals_fields(ev: dict) -> str:
    runs = ev["runs"]
    fields_ = list(next(iter(runs.values()))["accuracy"])
    out = ["| Reader | " + " | ".join(f.replace("_", " ") for f in fields_) + " | $ per 1,000 documents |", "|---|" + "--:|" * (len(fields_) + 1)]
    for k, r in runs.items():
        out.append(f"| {NAMES.get(k, k)} | " + " | ".join(f"{100 * r['accuracy'].get(f, 0):.1f}%" for f in fields_) + f" | ${r['usd_per_1000_docs']:.3f} |")
    return "\n".join(out)


def evals_langs(ev: dict) -> str:
    runs = ev["runs"]
    langs = list(runs["small_v2"]["by_language"])
    out = ["| Reader, share of fields right | " + " | ".join(LANGS[x].split(" ")[0] for x in langs) + " |", "|---|" + "--:|" * len(langs)]
    for k in ("small_v2", "small_next_v2", "large_v2"):
        out.append(f"| {NAMES[k]} | " + " | ".join(f"{100 * runs[k]['by_language'][x]:.1f}%" for x in langs) + " |")
    return "\n".join(out)


def gates(ev: dict) -> str:
    out = []
    for k, g in ev["gates"].items():
        imp = [f.replace("_", " ") for f, v in g["fields"].items() if v["improved"]] + [LANGS[x].split(" ")[0] for x, v in g["languages"].items() if v["improved"]]
        reg = [r.split(":")[1].replace("_", " ") if r.startswith("field") else LANGS[r.split(":")[1]].split(" ")[0] for r in g["regressed"]]
        detail = ([f"regressed: {', '.join(reg)}"] if reg else []) + ([f"improved: {', '.join(imp)}"] if imp else [])
        out.append(f"- {k.replace('_', ' ')}: {'**blocked**' if not g['pass'] else 'passes'}" + (f" ({'; '.join(detail)})" if detail else ""))
    return "\n".join(out)


def claims_table(claims: list[dict]) -> str:
    out = ["| | Claim (written before the held-out run) | Bar | Held-out value |", "|---|---|--:|--:|"]
    for c in claims:
        parts = ([f"≥ {c['min']:g}"] if "min" in c else []) + ([f"≤ {c['max']:g}"] if "max" in c else [])
        out.append(f"| {'✅' if c['held'] else '❌ missed'} | {c['text']} | {' and '.join(parts)} | {c['value']:,.3g} |")
    return "\n".join(out)


def render() -> None:
    dev = json.loads((RESULTS / "dev.json").read_text())
    hp = RESULTS / "heldout.json"
    held = json.loads(hp.read_text()) if hp.exists() else None
    src = held or dev
    s = src["summary"]
    d = s["designs"]
    ev = s["evals"] if held else dev["evals"]
    P = platform()
    p = d["platform"]
    vals = {
        "SOURCE": (
            f"held-out seeds {', '.join(map(str, src['seeds']))}: a new language (Polish, PLN), injection attempts 3% → 8%, altered totals 2% → 4%, "
            "scanned invoices 12% → 20%"
            if held
            else f"dev seeds {', '.join(map(str, src['seeds']))} (held-out not run yet)"
        ),
        "CLAIMS_N": f"{s['claims']:,}",
        "P_WRONG": one(p["wrong_per_1000"]),
        "R_WRONG": one(d["rules_rpa"]["wrong_per_1000"]),
        "M_WRONG": one(d["manual"]["wrong_per_1000"]),
        "L_WRONG": one(d["llm_only"]["wrong_per_1000"]),
        "STP": pct(p["straight_through"]),
        "SAVED": pct(s["minutes_saved_share"]),
        "COST": f"${p['llm_usd_per_100'] / 100:.4f}",
        "AUTO_DENIALS": str(p["auto_denials"]),
        "MIN_MANUAL": str(P["human"]["minutes_manual"]),
        "MIN_REVIEW": str(P["human"]["minutes_review"]),
        "CATCH": pct(P["human"]["catch_rate"]),
        "MANUAL_ERR": pct(P["human"]["manual_error"]),
        "SCOREBOARD": table(d, MAIN, ROWS),
        "BY_LANGUAGE": by_language(d, s["languages"]),
        "BY_EVENT": by_event(d, s["events"]),
        "ABLATIONS": ablations(d),
        "EVALS": evals_fields(ev),
        "EVAL_LANGS": evals_langs(ev),
        "GATES": gates(ev),
        "CLAIMS": claims_table(held["claims"]) if held else "_Held-out not run yet._",
        "CLAIMS_HELD": f"{sum(c['held'] for c in held['claims'])}/{len(held['claims'])}" if held else "–",
        "DEV_HASH": dev["hash"],
    }
    text = (ROOT / "docs" / "README.template.md").read_text()
    for k, v in vals.items():
        text = text.replace("{{" + k + "}}", v)
    (ROOT / "README.md").write_text(text)
    web = ROOT / "web" / "public" / "data"
    if web.parent.exists():
        web.mkdir(exist_ok=True)
        (web / "summary.json").write_text(
            json.dumps({"split": src["split"], "seeds": src["seeds"], "summary": s, "evals": ev, "claims": held["claims"] if held else []}, indent=1, sort_keys=True)
            + "\n"
        )
        (web / "examples.json").write_text((RESULTS / "examples.json").read_text())
