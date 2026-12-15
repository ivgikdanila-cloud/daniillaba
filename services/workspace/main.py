from fastapi import FastAPI
from pydantic import BaseModel
from typing import List, Dict

from services.common.errors import ProblemException, problem_handler
from services.common.broker import broker

app = FastAPI(title="workspace-service")
app.add_exception_handler(ProblemException, problem_handler)

SPACES = {
    "s1": {"id": "s1", "name": "Open Space", "capacity": 20, "tariffPerHour": 500.0},
    "s2": {"id": "s2", "name": "Meeting Room A", "capacity": 8, "tariffPerHour": 1200.0},
}
SLOTS = {
    "slot-1": {"id": "slot-1", "spaceId": "s1", "startAt": "2026-12-20T09:00:00Z", "endAt": "2026-12-20T10:00:00Z", "available": True},
    "slot-2": {"id": "slot-2", "spaceId": "s1", "startAt": "2026-12-20T10:00:00Z", "endAt": "2026-12-20T11:00:00Z", "available": True},
    "slot-3": {"id": "slot-3", "spaceId": "s2", "startAt": "2026-12-20T12:00:00Z", "endAt": "2026-12-20T13:00:00Z", "available": True},
}
HOLDS: Dict[str, dict] = {}


class Space(BaseModel):
    id: str
    name: str
    capacity: int
    tariffPerHour: float


class Slot(BaseModel):
    id: str
    spaceId: str
    startAt: str
    endAt: str
    available: bool


class ReserveRequest(BaseModel):
    bookingId: str
    slotId: str
    ttlSeconds: int = 900


class ReleaseRequest(BaseModel):
    bookingId: str


@app.get("/api/v1/spaces", response_model=List[Space])
def list_spaces():
    return list(SPACES.values())


@app.get("/api/v1/spaces/{space_id}/slots", response_model=List[Slot])
def list_slots(space_id: str):
    if space_id not in SPACES:
        raise ProblemException(404, "Space not found", space_id)
    return [s for s in SLOTS.values() if s["spaceId"] == space_id]


@app.post("/internal/v1/spaces/{space_id}/reserve")
async def reserve(space_id: str, req: ReserveRequest):
    if space_id not in SPACES:
        raise ProblemException(404, "Space not found", space_id)
    slot = SLOTS.get(req.slotId)
    if not slot or slot["spaceId"] != space_id:
        raise ProblemException(404, "Slot not found", req.slotId)
    if not slot["available"]:
        raise ProblemException(409, "Slot already reserved", req.slotId)
    slot["available"] = False
    HOLDS[req.bookingId] = {"slotId": req.slotId, "spaceId": space_id}
    await broker.publish("workspace.slot.reserved", {"bookingId": req.bookingId, "slotId": req.slotId})
    return {"bookingId": req.bookingId, "expiresAt": "2026-12-20T12:15:00Z"}


@app.post("/internal/v1/spaces/{space_id}/release", status_code=204)
async def release(space_id: str, req: ReleaseRequest):
    hold = HOLDS.pop(req.bookingId, None)
    if hold:
        slot = SLOTS.get(hold["slotId"])
        if slot:
            slot["available"] = True
        await broker.publish("workspace.slot.released", {"bookingId": req.bookingId, "slotId": hold["slotId"]})
    return None