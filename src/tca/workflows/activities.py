"""Temporal activities. Each is safe to retry: preparing a claim is a pure function of its documents (model reads are
seeded or, on a real model, re-run), and the payment carries the claim's idempotency key."""

from __future__ import annotations

import threading
from dataclasses import asdict

from temporalio import activity
from temporalio.exceptions import ApplicationError

from ..config import platform
from ..pipeline import designs as D
from .model import ClaimIn, to_claim

_REGISTRY: set[str] = set()  # paid-invoice fingerprints; Postgres in production


class Payments:
    """Stand-in for the payments API. ``pay`` with a key already used returns the first payment instead of paying twice."""

    def __init__(self) -> None:
        self._by_key: dict[str, dict] = {}
        self._lock = threading.Lock()
        self.executed = 0

    def pay(self, key: str, claim_id: str, amount_eur: float) -> dict:
        with self._lock:
            if key in self._by_key:
                return self._by_key[key]
            self.executed += 1
            p = {"payment_id": f"pay-{self.executed:06d}", "claim_id": claim_id, "amount_eur": round(amount_eur, 2), "key": key}
            self._by_key[key] = p
            return p


PAYMENTS = Payments()


@activity.defn
def prepare_claim(claim: ClaimIn) -> dict:
    """Read, check and compute. A 429 from the model API surfaces as a retryable error; Temporal backs off and retries.
    Synchronous: it runs in the worker's thread pool, so model calls never block the workflow event loop."""
    c = to_claim(claim)
    P = platform()
    attempt = activity.info().attempt if activity.in_activity() else 1
    S = D.Settings(model=P["default_model"], prompt=P["prompt_version"], routing=dict(P.get("read_routing", {})), durable=False, attempt_offset=attempt - 1)
    d = D.platform(c, P, S, _REGISTRY)
    if "rate_limited" in d.flags:
        raise ApplicationError("model API rate limited", type="RateLimited")  # Temporal retries with backoff
    out = asdict(d)
    out.pop("log", None)
    return out


@activity.defn
async def pay_claim(claim_id: str, amount_eur: float) -> dict:
    p = PAYMENTS.pay(f"claim:{claim_id}", claim_id, amount_eur)
    return p


@activity.defn
async def request_documents(claim_id: str, missing: list[str]) -> str:
    return f"asked the customer for {', '.join(missing)} on {claim_id}"


@activity.defn
async def record_fingerprint(fingerprint: str | None) -> None:
    if fingerprint:
        _REGISTRY.add(fingerprint)
