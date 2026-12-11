"""Uptime probe for the API readiness endpoint.

For a cron job or an external monitor:

    VOUCH_API_URL=https://api.example.com python -m scripts.check_health

Exit 0 when /ready answers 200, exit 1 otherwise, and print the reason.
"""

import os
import sys

import httpx


def main() -> int:
    base = os.environ.get("VOUCH_API_URL", "http://127.0.0.1:8000").rstrip("/")
    url = f"{base}/ready"
    try:
        response = httpx.get(url, timeout=10)
    except Exception as exc:  # noqa: BLE001 - a probe reports, it does not raise
        print(f"UNREACHABLE {url}: {exc}")
        return 1

    body = response.text.strip()[:200]
    if response.status_code == 200:
        print(f"READY {url} {body}")
        return 0

    print(f"NOT READY {url} status={response.status_code} body={body}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
