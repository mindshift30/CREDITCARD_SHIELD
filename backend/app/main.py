from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_settings
from app.database.session import check_database

app = FastAPI(title="CardShield AI", version="0.1.0", docs_url="/api/v1/docs", openapi_url="/api/v1/openapi.json", redoc_url=None)
app.add_middleware(
    CORSMiddleware, allow_origins=get_settings().cors_origins,
    allow_credentials=True, allow_methods=["GET"], allow_headers=["Accept"],
)


@app.get("/api/v1/health", tags=["health"])
def health(response: Response):
    database_ok = check_database()
    if not database_ok:
        response.status_code = 503
    return {"status": "ok" if database_ok else "degraded", "database": "connected" if database_ok else "unavailable", "simulated": True}
