"""Error reporting for unhandled backend failures.

Every unhandled exception is written to the application log with its request id
and route. When VOUCH_SENTRY_DSN is set and sentry-sdk is installed, the
exception is also sent to Sentry. The SDK is optional so a deployment without
it keeps working.
"""

import logging

from app.config import Settings, runtime_environment

logger = logging.getLogger(__name__)

_sentry_enabled = False


def init_error_reporting(settings: Settings) -> bool:
    """Set up Sentry when a DSN is configured. Return True when enabled."""
    global _sentry_enabled
    _sentry_enabled = False

    if not settings.sentry_dsn:
        return False

    try:
        import sentry_sdk
    except ImportError:
        logger.warning(
            "VOUCH_SENTRY_DSN is set but sentry-sdk is not installed; "
            "errors go to the log only"
        )
        return False

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=runtime_environment(settings) or "development",
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,
    )
    _sentry_enabled = True
    logger.info("Sentry error reporting enabled")
    return True


def sentry_enabled() -> bool:
    return _sentry_enabled


def report_unhandled(
    exc: BaseException,
    *,
    request_id: str | None,
    method: str,
    path: str,
) -> None:
    """Log an unhandled exception, and send it to Sentry when enabled."""
    logger.error(
        "Unhandled error on %s %s (request_id=%s)",
        method,
        path,
        request_id or "unknown",
        exc_info=exc,
    )

    if not _sentry_enabled:
        return

    import sentry_sdk

    with sentry_sdk.new_scope() as scope:
        if request_id:
            scope.set_tag("request_id", request_id)
        scope.set_context("request", {"method": method, "path": path})
        sentry_sdk.capture_exception(exc)
