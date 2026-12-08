"""CI smoke test against the compose stack: claims go through the API into Temporal workflows and come out paid,
waiting for a person, or denied by one. Standard library only."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

API = "http://localhost:8000"
INTAKE, HANDLER = {"x-api-key": "dev-intake"}, {"x-api-key": "dev-alice"}


def call(method: str, path: str, headers: dict, body: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(
        API + path, method=method, data=json.dumps(body).encode() if body is not None else None, headers={"content-type": "application/json", **headers}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def claim(ex: dict) -> dict:
    return {
        "claim_id": ex["claim_id"],
        "type": ex["type"],
        "product": ex["product"],
        "country": ex["country"],
        "language": ex["language"],
        "currency": ex["currency"],
        "trip_start": ex["trip"][0],
        "trip_end": ex["trip"][1],
        "insured": "Example Customer",
        "statement": ex["statement"],
        "documents": ex["documents"],
    }


def wait(cid: str, states: set[str]) -> dict:
    for _ in range(60):
        _, st = call("GET", f"/v1/claims/{cid}", HANDLER)
        if st.get("state") in states:
            return st
        time.sleep(1)
    raise SystemExit(f"{cid} never reached {states}: {st}")


def main() -> None:
    with open("results/examples.json") as f:
        examples = json.load(f)
    clean = next(e for e in examples if not e["events"])
    flagged = next(e for e in examples if "preexisting" in e["events"] and "missing_document" not in e["events"])
    assert call("POST", "/v1/claims", {"x-api-key": "dev-viewer"}, claim(clean))[0] == 403
    assert call("POST", "/v1/claims", INTAKE, claim(clean))[0] == 201
    paid = wait(clean["claim_id"], {"paid"})
    assert paid["payment_id"], paid
    assert call("POST", "/v1/claims", INTAKE, claim(flagged))[0] == 201
    wait(flagged["claim_id"], {"waiting_for_handler"})
    code, _ = call("POST", f"/v1/claims/{flagged['claim_id']}/decision", HANDLER, {"action": "deny"})
    assert code == 422, code
    code, _ = call("POST", f"/v1/claims/{flagged['claim_id']}/decision", HANDLER, {"action": "deny", "reason": "Condition known before travel, not declared."})
    assert code == 200, code
    wait(flagged["claim_id"], {"denied"})
    print("claims flowed through Temporal: paid, waited for a person, denied by a person")


if __name__ == "__main__":
    main()
