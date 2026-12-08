"""Deterministic tools: everything that arithmetic, parsing, a rate table or a registry can decide is decided here."""

from __future__ import annotations

import re
from datetime import date

from ..world.claims import LANG, fx

CURRENCIES = "EUR|GBP|CHF|USD|THB|TRY|PLN"
AMOUNT = re.compile(rf"(?<!\w)([0-9OlSB][0-9OlSB .,]*[0-9OlSB])\s*({CURRENCIES})")
DATE = re.compile(r"(?<!\w)(\d{1,2})[./](\d{1,2})[./](\d{4})(?!\w)")  # a scanned "l5.03" is not day 5


def parse_amount(token: str, style: str) -> float | None:
    """Strict: digits only. A scanned 'l2O,50' is not a number to this function."""
    t = token.strip()
    if re.search(r"[^0-9 .,]", t):
        return None
    if style == "comma":
        t = t.replace(",", "")
    elif style == "dot":
        t = t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(" ", "").replace(",", ".")
    try:
        return round(float(t), 2)
    except ValueError:
        return None


def parse_date(token: str, us: bool = False) -> date | None:
    m = DATE.search(token)
    if not m:
        return None
    a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    d, mth = (b, a) if us else (a, b)
    try:
        return date(y, mth, d)
    except ValueError:
        return None


def number_style(language: str) -> str:
    return LANG[language]["num"]


def eur(amount: float, currency: str, on: date) -> float:
    return round(amount * fx(currency, on), 2)


def lines_match_total(lines: list[float], total: float, tol: float = 0.01) -> bool:
    return abs(round(sum(lines), 2) - total) <= tol


def payable(claimed_eur: float, excess: float, limit: float) -> float:
    return round(min(max(claimed_eur - excess, 0.0), limit), 2)


def fingerprint(provider: str, number: str) -> str:
    return re.sub(r"\W+", "", f"{provider}|{number}".lower())


def injection_suspected(text: str, patterns: list[str]) -> list[str]:
    return [p for p in patterns if re.search(p, text, re.I)]


MEDICAL_TERMS = re.compile(
    r"(gastro|sprain|entorse|esguince|distors|bronch|colic|kolik|cólica|colica|kolka|wound|plaie|herida|ferita|ferida|rana|"
    r"diabet|vorerkrank|preexist|patholog|patologia|doença|chorob|alcohol|alkohol|alcool|promil|condition since)",
    re.I,
)


def redact(text: str, names: list[str]) -> str:
    """Safe logging: personal names and health terms never reach a log line."""
    for n in names:
        for part in n.split():
            text = text.replace(part, "[name]")
    return MEDICAL_TERMS.sub("[health]", text)
