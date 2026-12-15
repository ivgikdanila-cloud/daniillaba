from fastapi import FastAPI, Request
import httpx

app = FastAPI(title="api-gateway")

UPSTREAMS = {
    "/api/v1/spaces": "http://workspace:8001",
    "/api/v1/bookings": "http://booking:8003",
    "/api/v1/passes": "http://access:8004",
    "/api/v1/payments/webhook": "http://payment:8002",
}


@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy(path: str, request: Request):
    full = "/" + path
    upstream = None
    for prefix, url in UPSTREAMS.items():
        if full.startswith(prefix):
            upstream = url
            break
    if not upstream:
        return {"detail": "Route not found"}, 404

    async with httpx.AsyncClient() as client:
        r = await client.request(
            request.method,
            upstream + full,
            headers={k: v for k, v in request.headers.items() if k.lower() not in ("host",)},
            content=await request.body(),
            params=request.query_params,
        )
    return r.content, r.status_code, dict(r.headers)