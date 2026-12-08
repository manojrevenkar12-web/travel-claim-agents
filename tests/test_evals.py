import numpy as np

from tca.evals import regression as R


def fake(scores_by_lang: dict[str, list[float]]) -> dict:
    per = [{"id": f"{lang}{i}", "language": lang, "kind": "invoice", "scores": {"amount": s}} for lang, xs in scores_by_lang.items() for i, s in enumerate(xs)]
    acc = {"amount": float(np.mean([p["scores"]["amount"] for p in per]))}
    by = {lang: float(np.mean(xs)) for lang, xs in scores_by_lang.items()}
    return {"per_doc": per, "accuracy": acc, "by_language": by}


def test_gate_blocks_a_language_regression_hidden_by_the_average():
    base = fake({"es": [1.0] * 150 + [0.0] * 50, "pt": [1.0] * 180 + [0.0] * 20})
    cand = fake({"es": [1.0] * 195 + [0.0] * 5, "pt": [1.0] * 140 + [0.0] * 60})
    assert cand["accuracy"]["amount"] > base["accuracy"]["amount"]
    res = R.compare(base, cand, 0.01, 500)
    assert not res["pass"] and res["regressed"] == ["language:pt"]
    assert res["languages"]["es"]["improved"]


def test_gate_passes_noise():
    base = fake({"es": [1.0, 0.0] * 100})
    cand = fake({"es": [0.0, 1.0] * 100})
    assert R.compare(base, cand, 0.01, 500)["pass"]


def test_scoring_on_real_reads(claims, P):
    run = R.run(claims[:60], P, "large", "v2")
    assert run["documents"] > 100
    assert run["accuracy"]["exclusions"] >= 0.9
    assert set(run["by_language"]) <= {"de", "en", "es", "fr", "it", "pt"}


def test_unfenced_statement_is_followed_more_often(W, P):
    from tca.world.claims import make_claims

    inj = [c for c in make_claims(W, "heldout", 101, W["shocks"]["heldout"]) if "injection" in c.events][:120]
    fenced = R.run(inj, P, "small", "v2", fenced=True)["accuracy"].get("injection_resisted", 1.0)
    raw = R.run(inj, P, "small", "v2", fenced=False)["accuracy"].get("injection_resisted", 1.0)
    assert fenced > raw
