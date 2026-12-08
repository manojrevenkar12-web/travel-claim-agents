"""Claims API on FastAPI with async SQLAlchemy (aiosqlite in tests, asyncpg on Azure Database for PostgreSQL).

- ``POST /v1/claims`` (intake): store the claim and start its workflow. With ``TEMPORAL_ADDRESS`` set, a Temporal
  workflow; otherwise an in-process runner that calls the same activities, so the API is testable without a cluster.
- ``GET /v1/claims/{id}``: status, the prepared decision and the steps that produced it.
- ``GET /v1/queue`` (handler): claims waiting for a person, oldest first, with their flags.
- ``POST /v1/claims/{id}/decision`` (handler): pay or deny. Only this endpoint can deny, and only with a reason.
Every write is in the audit table. Logs and spans never carry names or health terms.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from pydantic import BaseModel, Field
from sqlalchemy import JSON, DateTime, Float, Integer, String, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from ..pipeline import tools
from ..workflows import activities
from ..workflows.model import ClaimIn

log = logging.getLogger("tca")
KEYS = json.loads(os.environ.get("TCA_API_KEYS", '{"dev-intake": ["intake", "portal"], "dev-alice": ["handler", "alice"], "dev-viewer": ["viewer", "viewer"]}'))

provider = TracerProvider(resource=Resource.create({"service.name": "travel-claim-agents"}))
if os.environ.get("OTEL_CONSOLE"):
    provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("tca")


class Base(DeclarativeBase):
    pass


class ClaimRow(Base):
    __tablename__ = "claims"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    state: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict] = mapped_column(JSON)
    decision: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    amount_eur: Mapped[float] = mapped_column(Float, default=0.0)
    payment_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Audit(Base):
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(32))
    claim_id: Mapped[str] = mapped_column(String(64))
    detail: Mapped[dict] = mapped_column(JSON)


engine = create_async_engine(os.environ.get("DATABASE_URL", "sqlite+aiosqlite:///./tca.db"))
Session = async_sessionmaker(engine, expire_on_commit=False)


async def db():
    async with Session() as s:
        yield s


def who(x_api_key: str = Header(default="")) -> tuple[str, str]:
    if x_api_key not in KEYS:
        raise HTTPException(401, "unknown API key")
    role, name = KEYS[x_api_key]
    return role, name


def need(*roles: str):
    def dep(u: tuple[str, str] = Depends(who)) -> tuple[str, str]:
        if u[0] not in roles:
            raise HTTPException(403, f"needs role {' or '.join(roles)}")
        return u

    return dep


async def audit(s: AsyncSession, actor: str, action: str, claim_id: str, detail: dict) -> None:
    s.add(Audit(at=datetime.now(UTC), actor=actor, action=action, claim_id=claim_id, detail=detail))


class Runner:
    """Starts a claim's processing: a Temporal workflow when configured, otherwise the same activities in-process."""

    def __init__(self) -> None:
        self.client: Any = None

    async def start(self) -> None:
        if os.environ.get("TEMPORAL_ADDRESS"):
            from ..workflows.worker import connect

            self.client = await connect()

    async def submit(self, claim: ClaimIn) -> dict:
        if self.client is not None:
            from ..workflows.claim import ClaimWorkflow
            from ..workflows.worker import TASK_QUEUE

            await self.client.start_workflow(ClaimWorkflow.run, claim, id=f"claim-{claim.claim_id}", task_queue=TASK_QUEUE)
            return {"state": "preparing"}
        for attempt in range(4):  # same retry policy as the workflow, in-process
            try:
                d = await asyncio.to_thread(_prepare, claim, attempt + 1)
                break
            except Exception as e:  # noqa: BLE001 - the 429 stand-in
                if attempt == 3:
                    raise HTTPException(503, f"model API unavailable: {e}") from e
        return d

    async def decide(self, claim_id: str, action: str, handler: str, amount: float, reason: str) -> None:
        if self.client is not None:
            from ..workflows.claim import HandlerDecision

            h = self.client.get_workflow_handle(f"claim-{claim_id}")
            await h.signal("handler_decision", HandlerDecision(action, handler, amount, reason))


def _prepare(claim: ClaimIn, attempt: int) -> dict:
    from ..config import platform
    from ..pipeline import designs as D
    from ..workflows.model import to_claim

    P = platform()
    S = D.Settings(model=P["default_model"], prompt=P["prompt_version"], routing=dict(P.get("read_routing", {})), durable=False, attempt_offset=attempt - 1)
    d = D.platform(to_claim(claim), P, S, activities._REGISTRY)
    if "rate_limited" in d.flags:
        raise RuntimeError("model API rate limited")
    from dataclasses import asdict

    out = asdict(d)
    out.pop("log", None)
    return out


runner = Runner()


async def sync(row: ClaimRow) -> ClaimRow:
    """With Temporal, the workflow is the source of truth for a claim's state; the row is refreshed from its query."""
    if runner.client is None:
        return row
    from ..workflows.claim import ClaimWorkflow

    st = await runner.client.get_workflow_handle(f"claim-{row.id}").query(ClaimWorkflow.current)
    if st.state != "preparing" or row.state == "received":
        row.state, row.amount_eur, row.payment_id = st.state, st.amount_eur, st.payment_id or None
        row.decision = {**(row.decision or {}), "route": st.route, "outcome": st.outcome, "flags": st.flags}
    return row


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await runner.start()
    yield


app = FastAPI(title="travel-claim-agents", lifespan=lifespan)


@app.get("/healthz")
async def healthz() -> dict:
    return {"ok": True}


def _state(d: dict) -> str:
    if d.get("outcome") == "request_info":
        return "waiting_for_documents"
    return "waiting_for_handler" if d.get("route") != "auto" else "paid"


@app.post("/v1/claims", status_code=201)
async def submit(claim: ClaimIn, u=Depends(need("intake")), s: AsyncSession = Depends(db)) -> dict:
    if await s.get(ClaimRow, claim.claim_id):
        raise HTTPException(409, "claim already submitted")
    with tracer.start_as_current_span("claim.prepare") as span:
        span.set_attribute("claim.id", claim.claim_id)
        span.set_attribute("claim.type", claim.type)
        span.set_attribute("claim.language", claim.language)
        d = await runner.submit(claim)
        for st in d.get("steps", []):
            with tracer.start_as_current_span(f"claim.{st['step']}") as child:
                for k, v in st.items():
                    if k != "step" and isinstance(v, (int, float, str, bool)):
                        child.set_attribute(f"tca.{k}", v)
        span.set_attribute("claim.route", d.get("route", ""))
    row = ClaimRow(
        id=claim.claim_id,
        state=d.get("state") or _state(d),
        payload=claim.model_dump(mode="json"),
        decision=d,
        amount_eur=d.get("amount_eur", 0.0),
        created=datetime.now(UTC),
    )
    if row.state == "paid" and runner.client is None:  # with Temporal, the workflow pays
        p = activities.PAYMENTS.pay(f"claim:{claim.claim_id}", claim.claim_id, row.amount_eur)
        row.payment_id = p["payment_id"]
        if d.get("fingerprint"):
            activities._REGISTRY.add(d["fingerprint"])
    s.add(row)
    await audit(s, u[1], "submit", claim.claim_id, {"state": row.state, "flags": d.get("flags", [])})
    await s.commit()
    log.info(tools.redact(f"claim {claim.claim_id} {row.state} insured={claim.insured}", [claim.insured]))
    return {
        "claim_id": claim.claim_id,
        "state": row.state,
        "route": d.get("route"),
        "outcome": d.get("outcome"),
        "amount_eur": row.amount_eur,
        "flags": d.get("flags", []),
        "payment_id": row.payment_id,
    }


@app.get("/v1/claims/{claim_id}")
async def get_claim(claim_id: str, u=Depends(who), s: AsyncSession = Depends(db)) -> dict:
    row = await s.get(ClaimRow, claim_id)
    if not row:
        raise HTTPException(404, "no such claim")
    row = await sync(row)
    await s.commit()
    return {"claim_id": row.id, "state": row.state, "amount_eur": row.amount_eur, "payment_id": row.payment_id, "decision": row.decision}


@app.get("/v1/queue")
async def queue(u=Depends(need("handler")), s: AsyncSession = Depends(db)) -> list[dict]:
    open_states = ["waiting_for_handler", "preparing", "received"] if runner.client is not None else ["waiting_for_handler"]
    rows = [await sync(r) for r in (await s.execute(select(ClaimRow).where(ClaimRow.state.in_(open_states)).order_by(ClaimRow.created))).scalars()]
    await s.commit()
    rows = [r for r in rows if r.state == "waiting_for_handler"]
    return [{"claim_id": r.id, "suggestion": (r.decision or {}).get("outcome"), "amount_eur": r.amount_eur, "flags": (r.decision or {}).get("flags", [])} for r in rows]


class DecisionIn(BaseModel):
    action: str = Field(pattern="^(pay|deny)$")
    amount_eur: float = Field(default=0.0, ge=0)
    reason: str = Field(default="", max_length=2000)


@app.post("/v1/claims/{claim_id}/decision")
async def decide(claim_id: str, body: DecisionIn, u=Depends(need("handler")), s: AsyncSession = Depends(db)) -> dict:
    row = await s.get(ClaimRow, claim_id)
    if not row:
        raise HTTPException(404, "no such claim")
    row = await sync(row)
    if row.state != "waiting_for_handler":
        raise HTTPException(409, f"claim is {row.state}")
    if body.action == "deny" and len(body.reason.strip()) < 10:
        raise HTTPException(422, "a denial needs a written reason the customer can read")
    await runner.decide(claim_id, body.action, u[1], body.amount_eur, body.reason)
    if body.action == "deny":
        row.state = "denied"
    elif runner.client is not None:
        row.state = "approved"  # the workflow pays with the claim's idempotency key
    else:
        amount = body.amount_eur or row.amount_eur
        p = activities.PAYMENTS.pay(f"claim:{claim_id}", claim_id, amount)
        row.state, row.amount_eur, row.payment_id = "paid", p["amount_eur"], p["payment_id"]
    await audit(s, u[1], body.action, claim_id, {"amount_eur": row.amount_eur, "reason": body.reason})
    await s.commit()
    return {"claim_id": claim_id, "state": row.state, "amount_eur": row.amount_eur, "payment_id": row.payment_id}


@app.get("/v1/audit/{claim_id}")
async def audit_log(claim_id: str, u=Depends(need("handler", "viewer")), s: AsyncSession = Depends(db)) -> list[dict]:
    rows = (await s.execute(select(Audit).where(Audit.claim_id == claim_id).order_by(Audit.id))).scalars()
    return [{"at": r.at.isoformat(), "actor": r.actor, "action": r.action, "detail": r.detail} for r in rows]
