import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.api.v1.router import api_router
from app.core.database import engine

settings = get_settings()
logger = logging.getLogger(__name__)

_INSECURE_SECRETS = {"", "change-me-in-production", "change-me"}


def _validate_production_settings() -> None:
    if settings.APP_ENV == "development":
        return
    problems = []
    if settings.SECRET_KEY in _INSECURE_SECRETS or len(settings.SECRET_KEY) < 32:
        problems.append("SECRET_KEY must be set to a random value of at least 32 characters")
    if settings.DEV_AUTH_BYPASS:
        problems.append("DEV_AUTH_BYPASS must not be enabled outside development")
    if settings.ALLOW_MOCK_COLLECTORS:
        problems.append("ALLOW_MOCK_COLLECTORS must not be enabled outside development")
    if problems:
        raise RuntimeError("Insecure configuration: " + "; ".join(problems))


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.core.scheduler import start_scheduler, stop_scheduler

    _validate_production_settings()
    if settings.dev_auth_bypass_active:
        logger.warning("DEV_AUTH_BYPASS is active: every request is authenticated as a platform admin")
    await start_scheduler()
    yield
    await stop_scheduler()
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    description="Agentic GRC platform: import evidence, map it to HIPAA / PCI DSS / ISO 27001 / SOC 2 / CMMC 2.0, "
    "then generate the SSP, POA&M and score reports.",
    version="0.1.2-alpha",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Auditor-Token"],
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "ok", "app": settings.APP_NAME}


@app.get("/health/ready")
async def health_ready():
    from sqlalchemy import text
    from app.core.database import async_session

    try:
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ready", "database": "ok"}
    except Exception as e:
        logger.error("Readiness check failed: %s", e)
        return JSONResponse(status_code=503, content={"status": "not_ready", "database": "unavailable"})
