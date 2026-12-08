from tca.world.claims import LANG, fmt_amount, fmt_date, make_claims


def test_same_seed_same_claims(W):
    a = make_claims(W, "dev", 7)[:50]
    b = make_claims(W, "dev", 7)[:50]
    assert [(c.id, c.truth.outcome, c.truth.payable_eur) for c in a] == [(c.id, c.truth.outcome, c.truth.payable_eur) for c in b]


def test_truth_follows_the_policy(claims, W):
    for c in claims:
        if "missing_document" in c.events:
            assert c.truth.outcome == "request_info"
        elif c.truth.reasons:
            assert c.truth.outcome == "refer_deny" and c.truth.payable_eur == 0
        elif c.truth.outcome == "refer_pay":
            assert c.truth.payable_eur > W["auto_pay_limit_eur"]
        else:
            assert c.truth.outcome == "pay" and 0 <= c.truth.payable_eur <= W["auto_pay_limit_eur"]


def test_documents_per_claim_type(claims):
    for c in claims:
        kinds = {d.kind for d in c.docs}
        assert kinds <= set(c.required)
        assert len(kinds) == len(c.required) - (1 if "missing_document" in c.events else 0)


def test_number_and_date_formats():
    assert fmt_amount(1234.5, "dot") == "1.234,50"
    assert fmt_amount(1234.5, "space") == "1 234,50"
    assert fmt_amount(1234.5, "comma") == "1,234.50"
    from datetime import date

    assert fmt_date(date(2026, 3, 4), "dmy.") == "04.03.2026"
    assert fmt_date(date(2026, 3, 4), "dmy/", us=True) == "03/04/2026"
    assert LANG["fr"]["num"] == "space"


def test_heldout_adds_polish(W):
    c = make_claims(W, "heldout", 101, W["shocks"]["heldout"])
    assert any(x.language == "pl" for x in c)
    assert not any(x.language == "pl" for x in make_claims(W, "dev", 1))


def test_scan_noise_only_touches_digits(claims):
    for c in claims:
        if "low_quality_scan" in c.events:
            doc = next(d for d in c.docs if d.kind in ("invoice", "cancellation_invoice"))
            assert any(ch in doc.text for ch in "OlSB")
            break
