import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.config.database import engine
from app.config.settings import settings
from app.services.demo_seed import seed_demo

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.demo_mode:
        summary = await run_in_threadpool(seed_demo, engine, settings.demo_user_id)
        logger.info("Demo seed %s (%s transactions created)", summary.status, summary.transactions)
    yield

app = FastAPI(title="FinPulse AI", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST", "PUT"])
app.include_router(api_router)
