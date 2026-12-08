"""The claim workflow. Durable: a worker can crash between any two steps and the claim resumes where it was.

prepare (retried with backoff on 429) -> ask for documents | pay automatically | wait for a claims handler
-> pay with the claim's idempotency key. Only a person's signal can deny, and a denial must carry a reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from .activities import pay_claim, prepare_claim, record_fingerprint, request_documents
    from .model import ClaimIn

MODEL_RETRY = RetryPolicy(initial_interval=timedelta(seconds=1), backoff_coefficient=4.0, maximum_interval=timedelta(seconds=16), maximum_attempts=4)
PAY_RETRY = RetryPolicy(initial_interval=timedelta(seconds=2), maximum_attempts=10)


@dataclass
class HandlerDecision:
    action: str  # pay | deny
    handler: str
    amount_eur: float = 0.0
    reason: str = ""


@dataclass
class Status:
    state: str = "received"  # received | preparing | waiting_for_documents | waiting_for_handler | paid | denied
    route: str = ""
    outcome: str = ""
    amount_eur: float = 0.0
    flags: list[str] = field(default_factory=list)
    payment_id: str = ""
    handler: str = ""
    reason: str = ""


@workflow.defn
class ClaimWorkflow:
    def __init__(self) -> None:
        self.status = Status()
        self.decision: HandlerDecision | None = None

    @workflow.run
    async def run(self, claim: ClaimIn) -> Status:
        self.status.state = "preparing"
        d = await workflow.execute_activity(prepare_claim, claim, start_to_close_timeout=timedelta(minutes=2), retry_policy=MODEL_RETRY)
        self.status.route, self.status.outcome, self.status.amount_eur, self.status.flags = d["route"], d["outcome"], d["amount_eur"], d["flags"]
        if d["outcome"] == "request_info":
            missing = [f.removeprefix("missing_") for f in d["flags"] if f.startswith("missing_")]
            await workflow.execute_activity(request_documents, args=[claim.claim_id, missing], start_to_close_timeout=timedelta(seconds=30))
            self.status.state = "waiting_for_documents"
            return self.status
        amount = d["amount_eur"]
        if d["route"] != "auto":
            self.status.state = "waiting_for_handler"
            await workflow.wait_condition(lambda: self.decision is not None, timeout=timedelta(days=14))
            assert self.decision is not None
            self.status.handler, self.status.reason = self.decision.handler, self.decision.reason
            if self.decision.action == "deny":
                self.status.state, self.status.outcome = "denied", "deny"
                return self.status
            amount = self.decision.amount_eur or amount
        p = await workflow.execute_activity(pay_claim, args=[claim.claim_id, amount], start_to_close_timeout=timedelta(seconds=30), retry_policy=PAY_RETRY)
        await workflow.execute_activity(record_fingerprint, d.get("fingerprint"), start_to_close_timeout=timedelta(seconds=10))
        self.status.state, self.status.outcome, self.status.amount_eur, self.status.payment_id = "paid", "pay", p["amount_eur"], p["payment_id"]
        return self.status

    @workflow.signal
    def handler_decision(self, decision: HandlerDecision) -> None:
        if decision.action == "deny" and not decision.reason.strip():
            return  # a denial without a reason is ignored; the API refuses it first
        if decision.action in ("pay", "deny") and self.decision is None:
            self.decision = decision

    @workflow.query
    def current(self) -> Status:
        return self.status
