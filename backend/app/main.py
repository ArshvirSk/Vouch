from contextlib import asynccontextmanager
import asyncio
import logging

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.routers import commitments, evidence, votes, users, admin, notifications, reports, jury_pool, auth, sources, dao, milestones, area, verdict_history, saved, anchor, bridging, bridging_metrics, jury_invite, client_errors
from app.jobs.deadline_worker import process_deadlines
from app.tasks.anchor import anchor_pending_commitments
from app.tasks.jury_selection import select_public_juries
from app.tasks.appeals import retry_waiting_appeals
from app.tasks.anchor_reputation import anchor_reputations
from app.services.milestone_service import check_milestones
from app.services.notification_delivery import deliver_pending_notifications
from app.services.error_reporting import init_error_reporting, report_unhandled
from app.tasks.run_lock import run_exclusive
from app.database import AsyncSessionLocal, get_db
from app.config import ensure_safe_runtime, get_settings
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.metrics import MetricsMiddleware
from app.services import metrics
from app.middleware.observability import (
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)

logger = logging.getLogger(__name__)

async def scheduled_check_milestones():
    async with AsyncSessionLocal() as db:
        await check_milestones(db)


async def scheduled_notification_delivery():
    async with AsyncSessionLocal() as db:
        await deliver_pending_notifications(db)

scheduler = AsyncIOScheduler()


def _exclusive(name: str, job):
    """Wrap a job so only one API process runs it (see tasks/run_lock.py)."""

    async def run():
        try:
            result = await run_exclusive(name, job)
        except Exception:
            metrics.record_job(name, False)
            raise
        metrics.record_job(name, True)
        return result

    return run


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle — starts the deadline scheduler."""
    settings = get_settings()
    ensure_safe_runtime(settings)
    init_error_reporting(settings)

    scheduler.add_job(
        _exclusive("deadline_worker", process_deadlines),
        "interval", minutes=5, id="deadline_worker",
    )
    scheduler.add_job(
        _exclusive("jury_selection", select_public_juries),
        "interval", minutes=15, id="jury_selection",
    )
    scheduler.add_job(
        _exclusive("waiting_appeals", retry_waiting_appeals),
        "interval", minutes=15, id="waiting_appeals",
    )
    scheduler.add_job(
        _exclusive("anchor_batch", anchor_pending_commitments),
        "interval", minutes=60, id="anchor_batch",
    )
    scheduler.add_job(
        _exclusive("anchor_reputation", anchor_reputations),
        "interval", minutes=60, id="anchor_reputation",
    )
    scheduler.add_job(
        _exclusive("milestone_check", scheduled_check_milestones),
        "interval", minutes=30, id="milestone_check",
    )
    scheduler.add_job(
        _exclusive("notification_delivery", scheduled_notification_delivery),
        "interval", minutes=2, id="notification_delivery",
    )
    scheduler.start()
    logger.info("Deadline scheduler started (every 5 minutes)")
    logger.info("Jury selection scheduler started (every 15 minutes)")
    logger.info("Waiting-appeal retry scheduler started (every 15 minutes)")
    logger.info("Batch anchoring scheduler started (every 60 minutes)")
    logger.info("Reputation anchoring scheduler started (every 60 minutes)")
    logger.info("Notification delivery scheduler started (every 2 minutes)")
    yield
    scheduler.shutdown()
    logger.info("Deadline scheduler stopped")


app = FastAPI(
    title="Vouch API",
    description="Decentralized accountability platform",
    version="0.5.0",
    lifespan=lifespan,
)

# Added first = innermost. Request IDs and security headers wrap every
# response, including rate-limit rejections.
app.add_middleware(RateLimitMiddleware)

# CORS — configured per environment, never a hardcoded localhost list.
_settings = get_settings()
_origins = [o.strip() for o in _settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(MetricsMiddleware)
app.add_middleware(RequestContextMiddleware)

# Register routers
app.include_router(commitments.router)
app.include_router(evidence.router)
app.include_router(votes.router)
app.include_router(users.router)
app.include_router(admin.router)
app.include_router(notifications.router)
app.include_router(reports.router)
app.include_router(jury_pool.router)
app.include_router(auth.router)
app.include_router(sources.router)
app.include_router(dao.router)
app.include_router(milestones.router)
app.include_router(area.router)
app.include_router(verdict_history.router)
app.include_router(saved.router)
app.include_router(anchor.router)
app.include_router(bridging.router)
app.include_router(bridging_metrics.router)
app.include_router(jury_invite.router)
app.include_router(client_errors.router)


@app.get("/metrics", response_class=PlainTextResponse)
async def metrics_endpoint():
    """Prometheus text metrics for the uptime monitor and alerts."""
    return PlainTextResponse(metrics.render())


@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.5.0"}


@app.get("/ready")
async def ready(db: AsyncSession = Depends(get_db)):
    await db.execute(text("SELECT 1"))
    return {"status": "ready"}


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    """Log every unhandled error with its request id instead of failing silently."""
    request_id = getattr(request.state, "request_id", None)
    report_unhandled(
        exc,
        request_id=request_id,
        method=request.method,
        path=request.url.path,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": request_id},
    )
