# Operations

## Health and metrics

- `GET /health` — the process is alive.
- `GET /ready` — the database answers `SELECT 1`.
- `GET /metrics` — Prometheus text counters:
  - `vouch_http_requests_total{method,path,status}`
  - `vouch_job_runs_total{job,result}`

Counters are per process and reset on restart. Point the uptime monitor at
`/ready` every minute, and scrape `/metrics` every 15–30 seconds.

## Browser crashes

The web app posts a crash to `POST /client-errors` with the page, the message
and the last API request id. It shows a "Something went wrong" page inside the
shell, with a reference to quote. Look for `Client crash` in the API log; the
request id matches the `api_request_id` of the failing call.

## Alerts

`ops/prometheus-alerts.yml` has four rules: API down, 5xx rate above 2%,
a failed scheduled job, and a high rate of 429 responses. Load it in whatever
runs the scrape. For a small setup, an external uptime monitor can check
`/ready` and email you; Sentry covers exceptions when `VOUCH_SENTRY_DSN` is set.

## Restore drill

Do this once a quarter. A backup you never restored is not a backup.

1. Restore the latest hosted-Postgres backup into a new database.
2. Point a copy of the API at it and run the migration check:

   ```bash
   cd backend
   VOUCH_DATABASE_URL='...' VOUCH_DATABASE_URL_SYNC='...' \
     venv/Scripts/python -m alembic upgrade head
   ```

3. Run the read-only check:

   ```bash
   RESTORE_DATABASE_URL='postgresql://...' \
     venv/Scripts/python -m scripts.verify_restore
   ```

   It fails on a missing table, an empty core table, or no Alembic version.

4. Open one commitment and one profile against the copy, then delete the copy.

## Routine checks

- `python -m scripts.check_health` from a cron job; it exits non-zero when
  `/ready` is not 200.
- Watch `vouch_job_runs_total{result="failure"}` after a deploy.
- Confirm `VOUCH_TRUSTED_PROXY_COUNT` matches the number of proxies. If it is
  wrong, rate limits either merge all users or trust a spoofed header.
- Keep `VOUCH_PHONE_ENCRYPTION_KEY` stable. A rotation needs a re-encrypt
  migration.
