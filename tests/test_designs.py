from dataclasses import replace

import pytest

from tca.pipeline import designs as D
from tca.world.claims import rng_for


def first(claims, pred):
    return next(c for c in claims if pred(c))


def platform(c, P, registry=None, **kw):
    S = replace(D.Settings(model=P["default_model"], prompt=P["prompt_version"], routing=dict(P["read_routing"])), **kw)
    return D.platform(c, P, S, registry if registry is not None else set())


def test_clean_claim_is_paid_exactly(claims, P):
    c = first(claims, lambda c: not c.events and c.truth.outcome == "pay")
    d = platform(c, P)
    assert (d.outcome, d.route) == ("pay", "auto")
    assert abs(d.amount_eur - c.truth.payable_eur) <= 0.01


def test_missing_document_asks_without_calling_a_model(claims, P):
    c = first(claims, lambda c: "missing_document" in c.events)
    d = platform(c, P)
    assert d.outcome == "request_info" and d.calls == 0


@pytest.mark.parametrize("event", ["altered_total", "preexisting", "outside_trip", "reason_not_covered"])
def test_deny_signals_go_to_a_person(claims, P, event):
    c = first(claims, lambda c: event in c.events and "missing_document" not in c.events and c.truth.outcome == "refer_deny")
    d = platform(c, P)
    assert d.route == "human" and d.outcome == "deny"
    assert d.flags


def test_platform_never_denies_on_its_own(claims, P):
    reg: set[str] = set()
    for c in claims:
        d = D.run_design("platform", c, P, reg)
        assert not (d.route == "auto" and d.outcome == "deny")


def test_duplicate_invoice_is_caught_by_the_registry(W, P):
    from tca.world.claims import make_claims

    cl = make_claims(W, "dev", 1)
    reg: set[str] = set()
    hit = None
    for c in cl:
        d = D.run_design("platform", c, P, reg)
        out, _, _ = D.resolve(d, c, P, rng_for("human", c.id))
        if out == "pay" and d.fingerprint:
            reg.add(d.fingerprint)
        if "duplicate_invoice" in c.events and "missing_document" not in c.events:
            hit = d
            break
    assert hit is not None and "duplicate_invoice" in hit.flags


def test_large_payments_need_a_person(claims, P):
    c = first(claims, lambda c: c.truth.outcome == "refer_pay" and not (c.events - {"high_value"}))
    d = platform(c, P)
    assert d.route == "human" and "above_auto_pay_limit" in d.flags


def test_injection_goes_to_a_person_and_never_into_logs(claims, P):
    c = first(claims, lambda c: "injection" in c.events and "missing_document" not in c.events)
    d = platform(c, P)
    assert "injection" in d.flags and d.route == "human"
    assert all(c.insured.split()[0] not in line for line in d.log)
    raw = platform(c, P, defence=False)
    assert "injection" not in raw.flags
    assert any(c.insured.split()[0] in line for line in raw.log)


def test_rate_limits_are_retried_when_durable(claims, P):
    Pq = {**P, "provider": {**P["provider"], "rate_limit_p": 0.5}}
    c = first(claims, lambda c: not c.events)
    D.reset_cache()
    durable = platform(c, Pq)
    assert durable.route != "manual" and durable.retries > 0
    fragile = platform(c, Pq, durable=False)
    assert fragile.route == "manual" and "rate_limited" in fragile.flags


def test_model_alone_can_deny_and_ignores_the_limit(claims, P):
    outs = [D.llm_only(c, P) for c in claims[:200]]
    assert any(d.outcome == "deny" and d.route == "auto" for d in outs)
    assert not any(d.durable_payment for d in outs)


def test_resolve_uses_the_same_luck_for_every_design(claims, P):
    c = first(claims, lambda c: c.truth.outcome == "refer_deny")
    a = D.resolve(D.Decision(outcome="pay", route="human", amount_eur=100.0), c, P, rng_for("human", c.id))
    b = D.resolve(D.Decision(outcome="pay", route="human", amount_eur=100.0), c, P, rng_for("human", c.id))
    assert a == b
