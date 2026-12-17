import uuid
from fastapi import FastAPI
from pydantic import BaseModel
from typing import Dict

from services.common.errors import ProblemException, problem_handler
from services.common.broker import broker

app = FastAPI(title="access-service")
app.add_exception_handler(ProblemException, problem_handler)

PASSES: Dict[str, dict] = {}


class VerifyRequest(BaseModel):
    qrCode: str


async def on_booking_confirmed(event: dict):
    bid = event.get("bookingId")
    PASSES[bid] = {
        "bookingId": bid,
        "qrCode": f"QR-{uuid.uuid4().hex[:8]}",
        "validFrom": "2026-12-20T09:00:00Z",
        "validTo": "2026-12-20T13:00:00Z",
    }
    await broker.publish("access.granted", {"bookingId": bid})


@app.on_event("startup")
async def subscribe_events():
    broker.subscribe("booking.confirmed", on_booking_confirmed)


@app.post("/internal/v1/events/booking")
async def receive_booking_event(event: dict):
    if event.get("eventType") == "booking.confirmed":
        await on_booking_confirmed(event)
    return {"ok": True}


@app.get("/api/v1/passes/{booking_id}")
def get_pass(booking_id: str):
    p = PASSES.get(booking_id)
    if not p:
        raise ProblemException(404, "Pass not found", booking_id)
    return p


@app.post("/internal/v1/access/verify")
def verify(req: VerifyRequest):
    for p in PASSES.values():
        if p["qrCode"] == req.qrCode:
            return {"allowed": True}
    return {"allowed": False, "reason": "Unknown QR"}