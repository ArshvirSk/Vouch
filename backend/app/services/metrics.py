"""Small in-process metrics registry, rendered in Prometheus text format.

No extra dependency is needed. Counters reset when the API restarts, which is
enough for alerting on readiness, error rate and job failures. A multi-instance
deployment should scrape each instance or add a shared backend later.
"""

import re
import threading
from collections import Counter

_UUID = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)

_lock = threading.Lock()
_requests: Counter[tuple[str, str, str]] = Counter()
_jobs: Counter[tuple[str, str]] = Counter()


def normalise_path(path: str) -> str:
    """Replace path ids so one route does not create endless label values."""
    normalised = _UUID.sub("{id}", path)
    return normalised.rstrip("/") or "/"


def record_request(method: str, path: str, status: int) -> None:
    with _lock:
        _requests[(method, normalise_path(path), str(status))] += 1


def record_job(name: str, ok: bool) -> None:
    with _lock:
        _jobs[(name, "success" if ok else "failure")] += 1


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render() -> str:
    """Return the current counters in Prometheus exposition format."""
    lines = [
        "# HELP vouch_http_requests_total HTTP requests handled, by route and status.",
        "# TYPE vouch_http_requests_total counter",
    ]
    with _lock:
        for (method, path, status), count in sorted(_requests.items()):
            lines.append(
                "vouch_http_requests_total"
                f'{{method="{_escape(method)}",path="{_escape(path)}",status="{status}"}}'
                f" {count}"
            )

        lines.extend([
            "# HELP vouch_job_runs_total Scheduled job runs, by name and result.",
            "# TYPE vouch_job_runs_total counter",
        ])
        for (name, result), count in sorted(_jobs.items()):
            lines.append(
                "vouch_job_runs_total"
                f'{{job="{_escape(name)}",result="{result}"}}'
                f" {count}"
            )

    return "\n".join(lines) + "\n"


def reset() -> None:
    """Clear the registry. Used by tests."""
    with _lock:
        _requests.clear()
        _jobs.clear()
