"""What a claim looks like when it enters the system (from the portal or an email inbox), and how it maps to the
pipeline's own type. The truth is unknown here: a real claim has no answer key."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from ..world.claims import Claim, Doc, Truth

REQUIRED = {"medical_abroad": ["invoice", "medical_report"], "trip_cancellation": ["booking", "cancellation_invoice", "reason_certificate"]}


class DocumentIn(BaseModel):
    kind: str = Field(pattern="^(invoice|medical_report|booking|cancellation_invoice|reason_certificate)$")
    language: str
    text: str = Field(max_length=20_000)


class ClaimIn(BaseModel):
    claim_id: str = Field(pattern=r"^[A-Za-z0-9_\-]{3,64}$")
    type: str = Field(pattern="^(medical_abroad|trip_cancellation)$")
    product: str = Field(pattern="^(basic|plus|premium)$")
    adventure_addon: bool = False
    country: str = Field(min_length=2, max_length=2)
    language: str
    currency: str
    trip_start: date
    trip_end: date
    insured: str
    statement: str = Field(default="", max_length=5_000)
    documents: list[DocumentIn]


def to_claim(c: ClaimIn) -> Claim:
    docs = [Doc(d.kind, d.language, d.text, {}) for d in c.documents]
    return Claim(
        c.claim_id,
        c.type,
        c.product,
        c.adventure_addon,
        c.country,
        c.language,
        c.currency,
        c.trip_start,
        c.trip_end,
        c.insured,
        docs,
        c.statement,
        set(),
        Truth("unknown", 0.0, []),
        submitted=date.today(),
        required=REQUIRED[c.type],
    )


def from_example(ex: dict) -> ClaimIn:
    return ClaimIn(
        claim_id=ex["claim_id"],
        type=ex["type"],
        product=ex["product"],
        country=ex["country"],
        language=ex["language"],
        currency=ex["currency"],
        trip_start=ex["trip"][0],
        trip_end=ex["trip"][1],
        insured="Example Customer",
        statement=ex["statement"],
        documents=[DocumentIn(**d) for d in ex["documents"]],
        adventure_addon=ex.get("adventure_addon", False),
    )
