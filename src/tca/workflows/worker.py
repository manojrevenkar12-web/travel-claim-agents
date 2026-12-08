"""The Temporal worker: one per pod on AKS, scaled on task-queue backlog."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.worker import Worker

from .activities import pay_claim, prepare_claim, record_fingerprint, request_documents
from .claim import ClaimWorkflow

TASK_QUEUE = "travel-claims"


def build(client: Client, executor: ThreadPoolExecutor) -> Worker:
    return Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[ClaimWorkflow],
        activities=[prepare_claim, pay_claim, request_documents, record_fingerprint],
        activity_executor=executor,
        max_concurrent_activities=int(os.environ.get("TCA_MAX_ACTIVITIES", "16")),
    )


async def connect() -> Client:
    return await Client.connect(
        os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"), namespace=os.environ.get("TEMPORAL_NAMESPACE", "default"), data_converter=pydantic_data_converter
    )


async def main() -> None:
    client = await connect()
    with ThreadPoolExecutor(max_workers=16) as ex:
        await build(client, ex).run()
