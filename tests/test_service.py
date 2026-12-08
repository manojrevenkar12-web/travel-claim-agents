import json
import os
from pathlib import Path

import pytest

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///" + str(Path(__file__).resolve().parent / "_service.db")
os.environ.pop("TEMPORAL_ADDRESS", None)

import httpx  # noqa: E402

from tca.config import RESULTS  # noqa: E402
from tca.service.app import Base, app, engine, lifespan  # noqa: E402
from tca.workflows.model import from_example  # noqa: E402

INTAKE, HANDLER, VIEWER = {"x-api-key": "dev-intake"}, {"x-api-key": "dev-alice"}, {"x-api-key": "dev-viewer"}


@pytest.fixture()
async def client():
    async with lifespan(app):
        async with engine.begin() as conn:  # a clean database per test
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            yield c


def examples():
    return json.loads((RESULTS / "examples.json").read_text())


def body(ex):
    return from_example(ex).model_dump(mode="json")


def pick(pred):
    return next(e for e in examples() if pred(e))


async def test_roles(client):
    ex = examples()[0]
    assert (await client.post("/v1/claims", json=body(ex))).status_code == 401
    assert (await client.post("/v1/claims", json=body(ex), headers=HANDLER)).status_code == 403
    assert (await client.get("/v1/queue", headers=VIEWER)).status_code == 403


async def test_clean_claim_is_paid_once(client):
    ex = pick(lambda e: not e["events"])
    r = await client.post("/v1/claims", json=body(ex), headers=INTAKE)
    assert r.status_code == 201 and r.json()["state"] == "paid" and r.json()["payment_id"]
    assert (await client.post("/v1/claims", json=body(ex), headers=INTAKE)).status_code == 409


async def test_denial_needs_a_person_and_a_reason(client):
    ex = pick(lambda e: "preexisting" in e["events"] and "missing_document" not in e["events"])
    r = await client.post("/v1/claims", json=body(ex), headers=INTAKE)
    assert r.json()["state"] == "waiting_for_handler" and r.json()["outcome"] == "deny"
    q = (await client.get("/v1/queue", headers=HANDLER)).json()
    assert [x["claim_id"] for x in q] == [ex["claim_id"]]
    cid = ex["claim_id"]
    assert (await client.post(f"/v1/claims/{cid}/decision", json={"action": "deny"}, headers=HANDLER)).status_code == 422
    ok = await client.post(f"/v1/claims/{cid}/decision", json={"action": "deny", "reason": "Pre-existing condition not declared at purchase."}, headers=HANDLER)
    assert ok.json()["state"] == "denied"
    assert (await client.post(f"/v1/claims/{cid}/decision", json={"action": "pay"}, headers=HANDLER)).status_code == 409
    trail = (await client.get(f"/v1/audit/{cid}", headers=VIEWER)).json()
    assert [t["action"] for t in trail] == ["submit", "deny"] and trail[1]["actor"] == "alice"


async def test_missing_document_waits_for_the_customer(client):
    ex = pick(lambda e: "missing_document" in e["events"])
    r = await client.post("/v1/claims", json=body(ex), headers=INTAKE)
    assert r.json()["state"] == "waiting_for_documents"
    assert any(f.startswith("missing_") for f in r.json()["flags"])
