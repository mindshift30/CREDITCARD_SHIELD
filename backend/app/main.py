from fastapi import FastAPI, Response, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from app.routers import auth, workspaces, transactions, investigations, insights, live, rules, customer_portal, reports, saas, intelligence, knowledge, ai, catalogue
from app.workers.agents import lifespan
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_settings
from app.database.session import check_database

app = FastAPI(lifespan=lifespan,title="CardShield AI", version="0.1.0", docs_url="/api/v1/docs", openapi_url="/api/v1/openapi.json", redoc_url=None)
app.add_middleware(
    CORSMiddleware, allow_origins=get_settings().cors_origins,
    allow_credentials=True, allow_methods=["GET","POST","PUT","PATCH","DELETE","OPTIONS"], allow_headers=["Accept","Authorization","Content-Type","X-Organisation-ID","X-API-Key"],
)


@app.get("/api/v1/health", tags=["health"])
def health(response: Response):
    database_ok = check_database()
    if not database_ok:
        response.status_code = 503
    return {"status": "ok" if database_ok else "degraded", "database": "connected" if database_ok else "unavailable", "simulated": True}

@app.middleware("http")
async def request_id(request, call_next):
    from uuid import uuid4
    response = await call_next(request)
    response.headers["X-Request-ID"] = str(uuid4())
    return response

app.include_router(catalogue.router,prefix="/api/v1")
app.include_router(ai.router,prefix="/api/v1")
app.include_router(knowledge.router,prefix="/api/v1")
app.include_router(intelligence.router,prefix="/api/v1")
app.include_router(saas.router,prefix="/api/v1")
app.include_router(auth.router,prefix="/api/v1")
app.include_router(workspaces.router,prefix="/api/v1")
app.include_router(transactions.router,prefix="/api/v1")
app.include_router(investigations.router,prefix="/api/v1")
app.include_router(insights.router,prefix="/api/v1")
app.include_router(live.router,prefix="/api/v1")
app.include_router(customer_portal.router,prefix="/api/v1")
app.include_router(reports.router,prefix="/api/v1")
app.include_router(rules.router,prefix="/api/v1")

@app.exception_handler(RequestValidationError)
async def safe_validation(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422,content={"detail":"Invalid input; verify required fields and formats."})

@app.exception_handler(IntegrityError)
async def safe_conflict(request: Request, exc: IntegrityError):
    return JSONResponse(status_code=409,content={"detail":"Record conflicts with existing data."})
