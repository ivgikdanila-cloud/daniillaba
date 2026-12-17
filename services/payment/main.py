import uuid
import httpx
from fastapi import FastAPI, Header
from pydantic import BaseModel
from typing import Dict, Optional

from services.common.errors import ProblemException, problem_handler
from services.common.idempotency import idempotency_store
from services.common.broker import broker

app = FastAPI(title="payment-service")
app.add_exception_handler(ProblemException, problem_handler)

PAYMENTS: Dict[str, dict] = {}
REFUNDS: Dict[str, dict] = {}

BOOKING_URL = "http://booking:8003"


class CreatePaymentRequest(BaseModel):
    bookingId: str
    amount: float
    currency: str = "RUB"


class RefundRequest(BaseModel):
    paymentId: str
    reason: str


@app.post("/internal/v1/payments", status_code=201)
async def create_payment(req: CreatePaymentRequest, idempotency_key: Optional[str] = Header(None)):
    if idempotency_key:
        existing = idempotency_store.get(idempotency_key)
        if existing:
            return existing
    pid = str(uuid.uuid4())
    payment = {
        "id": pid,
        "bookingId": req.bookingId,
        "amount": req.amount,
        "currency": req.currency,
        "status": "INITIATED",
        "paymentUrl": f"https://mock-pay.local/pay/{pid}",
    }
    PAYMENTS[pid] = payment
    if idempotency_key:
        idempotency_store.put(idempotency_key, payment)
    return payment


@app.post("/api/v1/payments/webhook")
async def payment_webhook(payload: dict):
    pid = payload.get("paymentId")
    status = payload.get("status")
    p = PAYMENTS.get(pid)
    if not p:
        raise ProblemException(404, "Payment not found", str(pid))
    p["status"] = status
    event_type = "payment.completed" if status == "SUCCEEDED" else "payment.failed"
    event = {
        "eventType": event_type,
        "paymentId": pid,
        "bookingId": p["bookingId"],
        "amount": p["amount"],
        "reason": payload.get("reason"),
    }
    await broker.publish(event_type, event)
    async with httpx.AsyncClient() as client:
        await client.post(f"{BOOKING_URL}/internal/v1/events/payment", json=event, timeout=5.0)
    return {"ok": True}


@app.post("/internal/v1/refunds", status_code=201)
async def create_refund(req: RefundRequest, idempotency_key: Optional[str] = Header(None)):
    if idempotency_key:
        existing = idempotency_store.get(idempotency_key)
        if existing:
            return existing
    p = PAYMENTS.get(req.paymentId)
    if not p:
        raise ProblemException(404, "Payment not found", req.paymentId)
    rid = str(uuid.uuid4())
    refund = {"id": rid, "paymentId": req.paymentId, "reason": req.reason, "status": "COMPLETED"}
    REFUNDS[rid] = refund
    p["status"] = "REFUNDED"
    if idempotency_key:
        idempotency_store.put(idempotency_key, refund)
    await broker.publish("refund.completed", {"refundId": rid, "bookingId": p["bookingId"]})
    return refund