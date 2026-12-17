from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
import httpx

app = FastAPI(title="api-gateway")

UPSTREAMS = {
    "/api/v1/spaces": "http://workspace:8001",
    "/api/v1/bookings": "http://booking:8003",
    "/api/v1/passes": "http://access:8004",
    "/api/v1/payments/webhook": "http://payment:8002",
}


@app.get("/", response_class=HTMLResponse)
def root():
    return """
    <!DOCTYPE html>
    <html lang="ru">
    <head>
        <meta charset="UTF-8">
        <title>Lab 4 — Coworking</title>
        <style>
            body { font-family: Arial, sans-serif; max-width: 800px; margin: 40px auto; padding: 0 20px; }
            h1 { color: #2c3e50; }
            h2 { color: #34495e; margin-top: 30px; }
            ul { line-height: 1.8; }
            a { color: #2980b9; text-decoration: none; }
            a:hover { text-decoration: underline; }
            .note { background: #eaf2f8; padding: 12px; border-radius: 6px; }
        </style>
    </head>
    <body>
        <h1>Микросервисы коворкинга — Лабораторная №4</h1>
        <p class="note">Клиент обращается только к Gateway. Ниже — ссылки на Swagger каждого сервиса и на API через Gateway.</p>

        <h2>Swagger UI сервисов</h2>
        <ul>
            <li><a href="http://localhost:8001/docs">workspace-service — пространства и слоты</a></li>
            <li><a href="http://localhost:8003/docs">booking-service — брони, оркестратор саги</a></li>
            <li><a href="http://localhost:8002/docs">payment-service — платежи и возвраты</a></li>
            <li><a href="http://localhost:8004/docs">access-service — QR-пропуска</a></li>
            <li><a href="http://localhost:8090/docs">mock payment gateway — заглушка шлюза</a></li>
        </ul>

        <h2>API через Gateway</h2>
        <ul>
            <li><a href="http://localhost:8000/api/v1/spaces">GET /api/v1/spaces</a></li>
            <li><a href="http://localhost:8000/api/v1/spaces/s1/slots">GET /api/v1/spaces/s1/slots</a></li>
            <li><a href="http://localhost:8000/api/v1/bookings">GET /api/v1/bookings</a></li>
        </ul>

        <h2>Документация</h2>
        <ul>
            <li><a href="https://github.com/ivgikdanila-cloud/daniillaba/blob/main/docs/demo-scenarios.md">docs/demo-scenarios.md</a></li>
            <li><a href="https://github.com/ivgikdanila-cloud/daniillaba/blob/main/README.md">README.md</a></li>
        </ul>
    </body>
    </html>
    """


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