import asyncio
import logging
from contextlib import asynccontextmanager

import boto3
from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse

from financial_ai.api.middleware.auth import ApiKeyMiddleware
from financial_ai.api.routers import analyses as analyses_router
from financial_ai.api.routers import audit as audit_router
from financial_ai.api.routers import health as health_router
from financial_ai.api.routers import history as history_router
from financial_ai.api.routers import proposals as proposals_router
from financial_ai.api.routers import reviews as reviews_router
from financial_ai.application.outbox_relay import OutboxRelay
from financial_ai.infrastructure.config import AppConfig
from financial_ai.infrastructure.database import build_engine, build_session_factory
from financial_ai.infrastructure.logging import setup_logging, setup_otel
from financial_ai.infrastructure.persistence.repositories.outbox_repository import (
    SqlAlchemyOutboxRepository,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging("financial-ai-api")
    setup_otel("financial-ai-api")
    config = AppConfig()
    engine = build_engine(config.DATABASE_URL.get_secret_value())
    session_factory = build_session_factory(engine)
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.api_key = config.API_KEY.get_secret_value()

    sqs_client = boto3.client("sqs", region_name=config.AWS_DEFAULT_REGION)
    relay_shutdown = asyncio.Event()
    relay = OutboxRelay(session_factory, SqlAlchemyOutboxRepository, sqs_client, config.SQS_QUEUE_URL)
    relay_task = asyncio.create_task(relay.run(relay_shutdown))
    logger.info("OutboxRelay started")

    try:
        yield
    finally:
        relay_shutdown.set()
        await relay_task
        await engine.dispose()
        logger.info("OutboxRelay stopped")


app = FastAPI(
    title="Financial AI Agent",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(ApiKeyMiddleware)
app.include_router(health_router.router)
app.include_router(proposals_router.router)
app.include_router(analyses_router.router)
app.include_router(audit_router.router)
app.include_router(history_router.router)
app.include_router(reviews_router.router)


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "VALIDATION_ERROR", "message": str(exc), "trace_id": ""}},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail
    if isinstance(detail, dict) and "error" in detail:
        content = detail
    else:
        content = {"error": {"code": "HTTP_ERROR", "message": str(detail), "trace_id": ""}}
    return JSONResponse(status_code=exc.status_code, content=content)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "INTERNAL_SERVER_ERROR", "message": str(exc), "trace_id": ""}},
    )


def run_app() -> None:
    import uvicorn

    uvicorn.run("financial_ai.api.main:app", host="0.0.0.0", port=8000)
