from tca.lab.run import check


def test_claim_checks():
    s = {"designs": {"platform": {"wrong_per_1000": 3.0}, "rules_rpa": {"wrong_per_1000": 30.0}}, "evals": {"gates": {"g": {"pass": False}}}}
    assert check(s, {"metric": "platform.wrong_per_1000", "max": 8}) == (True, 3.0)
    assert check(s, {"metric": "platform.wrong_per_1000", "ratio_to": "rules_rpa.wrong_per_1000", "max": 0.3}) == (True, 0.1)
    assert check(s, {"metric": "evals.gates.g.pass", "max": 0}) == (True, 0.0)
    assert check(s, {"metric": "rules_rpa.wrong_per_1000", "minus": "platform.wrong_per_1000", "min": 30})[0] is False
