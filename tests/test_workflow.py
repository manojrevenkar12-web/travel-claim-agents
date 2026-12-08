"""Temporal workflow tests on the time-skipping test server. The server binary is downloaded on first use; where that
download is not possible (an offline sandbox), the tests skip. CI runs them."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from tca.config import RESULTS
from tca.workflows.model import from_example

temporal = pytest.importorskip("temporalio.testing")


@pytest.fixture()
async def env():
    from temporalio.contrib.pydantic import pydantic_data_converter

    try:
        e = await temporal.WorkflowEnvironment.start_time_skipping(data_converter=pydantic_data_converter)
    except Exception as ex:  # noqa: BLE001
        pytest.skip(f"Temporal test server unavailable here: {ex.__class__.__name__}")
    async with e:
        yield e


def example(pred):
    return next(e for e in json.loads((RESULTS / "examples.json").read_text()) if pred(e))


async def run(env, ex, signal=None):
    from tca.workflows.claim import ClaimWorkflow
    from tca.workflows.worker import TASK_QUEUE, build

    claim = from_example(ex).model_copy(update={"claim_id": f"{ex['claim_id']}-{uuid.uuid4().hex[:6]}"})
    with ThreadPoolExecutor(4) as pool:
        async with build(env.client, pool):
            h = await env.client.start_workflow(ClaimWorkflow.run, claim, id=f"claim-{claim.claim_id}", task_queue=TASK_QUEUE)
            if signal:
                await env.sleep(5)
                assert (await h.query(ClaimWorkflow.current)).state == "waiting_for_handler"
                await h.signal(ClaimWorkflow.handler_decision, signal)
            return await h.result()


async def test_clean_claim_is_paid(env):
    st = await run(env, example(lambda e: not e["events"]))
    assert st.state == "paid" and st.payment_id


async def test_only_a_person_denies(env):
    from tca.workflows.claim import HandlerDecision

    st = await run(
        env,
        example(lambda e: "preexisting" in e["events"] and "missing_document" not in e["events"]),
        HandlerDecision("deny", "alice", 0.0, "Pre-existing condition not declared."),
    )
    assert st.state == "denied" and st.handler == "alice"


async def test_missing_document_asks_the_customer(env):
    st = await run(env, example(lambda e: "missing_document" in e["events"]))
    assert st.state == "waiting_for_documents"


def test_prepare_activity_runs_outside_a_worker():
    from tca.workflows.activities import PAYMENTS, prepare_claim

    ex = example(lambda e: not e["events"])
    d = prepare_claim(from_example(ex))
    assert d["route"] == "auto" and d["outcome"] == "pay" and "log" not in d
    a = PAYMENTS.pay("claim:x", "x", 10.0)
    assert PAYMENTS.pay("claim:x", "x", 10.0) == a  # the idempotency key pays once
