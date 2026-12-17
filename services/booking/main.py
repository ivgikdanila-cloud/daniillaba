import uuid
import httpx
from fastapi import FastAPI, Header
from pydantic import BaseModel
from typing import Dict, Optional, List

from services.common.errors import ProblemException, problem_handler
from services.common.idempotency import idempotency_store
from services.common.broker import broker

app = FastAPI(title="booking-service")
app.add_exception_handler(ProblemException, problem_handler)

BOOKINGS: Dict[str, dict] = {}
RESERVATIONS: Dict[str, dict] = {}
CANCELLED_EVENTS: List[dict] = []

WORKSPACE_URL = "http://workspace:8001"
PAYMENT_URL = "http://payment:8002"
ACCESS_URL = "http://access:8004"


class CreateBookingRequest(BaseModel):
    spaceId: str
    slotId: str
    userId: str


async def _reserve(space_id: str, booking_id: str, slot_id: str):
    async with httpx.AsyncClient() as client:
        r = await client.post(f"{WORKSPACE_URL}/internal/v1/spaces/{space_id}/reserve",
                              json={"bookingId": booking_id, "slotId": slot_id}, timeout=5.0)
        if r.status_code == 409:
            raise ProblemException(409, "Slot already reserved", r.text)
        r.raise_for_status()
        return r.json()


async def _release(space_id: str, booking_id: str):
    async with httpx.AsyncClient() as client:
        await client.post(f"{WORKSPACE_URL}/internal/v1/spaces/{space_id}/release",
                          json={"bookingId": booking_id}, timeout=5.0)


async def _create_payment(booking_id: str, amount: float, idempotency_key: str):
    async with httpx.AsyncClient() as client:
        r = await client.post(f"{PAYMENT_URL}/internal/v1/payments",
                              json={"bookingId": booking_id, "amount": amount},
                              headers={"Idempotency-Key": idempotency_key}, timeout=5.0)
        if r.status_code >= 500:
            raise ProblemException(503, "Payment unavailable", r.text)
        r.raise_for_status()
        return r.json()


async def on_payment_completed(event: dict):
    bid = event.get("bookingId")
    b = BOOKINGS.get(bid)
    if b and b["status"] == "PENDING_PAYMENT":
        b["status"] = "CONFIRMED"
        await broker.publish("booking.confirmed", {"bookingId": bid})
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{ACCESS_URL}/internal/v1/events/booking",
                json={"eventType": "booking.confirmed", "bookingId": bid},
                timeout=5.0,
            )


async def on_payment_failed(event: dict):
    bid = event.get("bookingId")
    b = BOOKINGS.get(bid)
    if not b or b["status"] != "PENDING_PAYMENT":
        return
    b["status"] = "CANCELLED"
    res = RESERVATIONS.get(bid)
    if res:
        await _release(res["spaceId"], bid)
    CANCELLED_EVENTS.append({"bookingId": bid, "reason": event.get("reason")})
    await broker.publish("booking.cancelled", {"bookingId": bid})


@app.on_event("startup")
async def subscribe_events():
    broker.subscribe("payment.completed", on_payment_completed)
    broker.subscribe("payment.failed", on_payment_failed)


@app.post("/internal/v1/events/payment")
async def receive_payment_event(event: dict):
    event_type = event.get("eventType")
    if event_type == "payment.completed":
        await on_payment_completed(event)
    elif event_type == "payment.failed":
        await on_payment_failed(event)
    return {"ok": True}


@app.post("/api/v1/bookings", status_code=201)
async def create_booking(req: CreateBookingRequest, idempotency_key: Optional[str] = Header(None)):
    if idempotency_key:
        existing = idempotency_store.get(idempotency_key)
        if existing:
            return existing

    bid = str(uuid.uuid4())
    booking = {
        "id": bid,
        "status": "PENDING_PAYMENT",
        "spaceId": req.spaceId,
        "slotId": req.slotId,
        "userId": req.userId,
        "amount": 0.0,
    }
    BOOKINGS[bid] = booking

    try:
        await _reserve(req.spaceId, bid, req.slotId)
    except ProblemException:
        booking["status"] = "REJECTED"
        raise
    RESERVATIONS[bid] = {"spaceId": req.spaceId}

    amount = 500.0
    try:
        payment = await _create_payment(bid, amount, idempotency_key or str(uuid.uuid4()))
    except ProblemException:
        booking["status"] = "CANCELLED"
        await _release(req.spaceId, bid)
        raise

    booking["amount"] = amount
    booking["paymentUrl"] = payment.get("paymentUrl")

    if idempotency_key:
        idempotency_store.put(idempotency_key, booking)

    await broker.publish("booking.created", {"bookingId": bid})
    return booking


@app.get("/api/v1/bookings")
def list_bookings():
    return list(BOOKINGS.values())


@app.get("/api/v1/bookings/{booking_id}")
def get_booking(booking_id: str):
    b = BOOKINGS.get(booking_id)
    if not b:
        raise ProblemException(404, "Booking not found", booking_id)
    return b


@app.delete("/api/v1/bookings/{booking_id}", status_code=204)
async def cancel_booking(booking_id: str):
    b = BOOKINGS.get(booking_id)
    if not b:
        raise ProblemException(404, "Booking not found", booking_id)
    if b["status"] not in ("PENDING_PAYMENT", "CONFIRMED"):
        raise ProblemException(409, "Cannot cancel", b["status"])
    b["status"] = "CANCELLED"
    res = RESERVATIONS.get(booking_id)
    if res:
        await _release(res["spaceId"], booking_id)
    await broker.publish("booking.cancelled", {"bookingId": booking_id})
    return None