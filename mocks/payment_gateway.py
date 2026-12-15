from fastapi import FastAPI
from pydantic import BaseModel
import httpx

app = FastAPI()


class PayResult(BaseModel):
    paymentId: str
    status: str
    reason: str | None = None


@app.post("/mock/pay")
async def pay(res: PayResult):
    async with httpx.AsyncClient() as client:
        await client.post("http://payment:8002/api/v1/payments/webhook", json=res.model_dump())
    return {"ok": True}