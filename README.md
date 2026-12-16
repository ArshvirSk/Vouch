<p align="center">
  <img src="assets/banner.png" alt="Vouch — Commitment, Evidence, Jury Verdict, On-Chain Reputation" width="100%" />
</p>

<h1 align="center">Vouch</h1>

<p align="center"><strong>Promises, Proven.</strong> Commitment → evidence → jury verdict → reputation. An accountability platform where promises are public, evidence is verifiable and reputation is attested on-chain.</p>

<p align="center">
  <img alt="Next.js" src="https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-Python-009688?logo=fastapi&logoColor=white" />
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white" />
  <img alt="Redis" src="https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white" />
  <img alt="Solidity" src="https://img.shields.io/badge/Solidity-0.8.24-363636?logo=solidity&logoColor=white" />
  <img alt="Polygon" src="https://img.shields.io/badge/Polygon-Amoy-8247E5?logo=polygon&logoColor=white" />
  <img alt="Gemini" src="https://img.shields.io/badge/Gemini-AI-4285F4?logo=google&logoColor=white" />
  <img alt="Privy" src="https://img.shields.io/badge/Auth-Privy-6C47FF?logoColor=white" />
</p>

## What is Vouch?

Saying you will do something is free; proving it is not. Vouch turns a claim into a tracked commitment with milestones, evidence, a jury vote and a reputation score that follows the person across outcomes. The same primitive is applied three ways: peer accountability between friends, DAO proposal tracking, and public-figure promises extracted from transcripts. Reputation is signed by the backend with EIP-191 and stored by a contract on Polygon Amoy, and commitment batches are anchored with Merkle roots so the published state is verifiable rather than trusted.

## Screenshots

The screens captured by the Playwright smoke test. They use recorded API fixtures, not a live database, so the layout and locale switching are real but the data is demo data.

| Landing (EN, 1440px) | Home feed (EN, desktop) | Home feed (EN, mobile) |
| --- | --- | --- |
| ![Landing](frontend/e2e/screenshots/landing-1440-normal.png) | ![Home desktop](frontend/e2e/screenshots/desktop-en-home.png) | ![Home mobile](frontend/e2e/screenshots/390-en-home.png) |

| Commitment detail | Create flow | Moderation queue |
| --- | --- | --- |
| ![Commitment](frontend/e2e/screenshots/desktop-en-commitment.png) | ![Create](frontend/e2e/screenshots/desktop-en-create.png) | ![Moderation](frontend/e2e/screenshots/mod-1440-en-moderation-moderator.png) |

Regenerate them with `cd frontend && npm run test:ui`.

## Features

### Implemented

| Area | What it does | Where |
| --- | --- | --- |
| Commitments | Create, read and list commitments with states and deadlines; the author can edit or delete one while it is open and unjudged | `backend/app/routers/commitments.py` |
| Milestones | Add, delete, submit and verify milestones per commitment | `backend/app/routers/milestones.py` |
| Evidence | Submit and list evidence attached to a commitment | `backend/app/routers/evidence.py` |
| Juries | Ward-bound civic pools, cross-cluster bridging, invite acceptance, one appeal per disputed verdict, slashable reputation bonds | `backend/app/routers/jury_pool.py`, `routers/jury_invite.py`, `services/bridging.py` |
| Languages | English, Hindi, and Marathi UI drafts; user locale stored in the profile | `frontend/src/lib/i18n.tsx`, `TRANSLATION_REVIEW.md` |
| Verdicts | Verdict history per user and commitment | `backend/app/routers/verdict_history.py` |
| Discovery | Server-side search, real My Commitments / My Activity pages | `frontend/src/app/explore`, `my-*` |
| Saved | Durable per-user bookmarks | `backend/app/routers/saved.py` |
| Moderation | Source/extraction/contradiction/report queues and decisions | `frontend/src/app/moderation` |
| Reputation | Recomputation job plus per-user reputation records | `backend/app/jobs/reputation_recompute.py`, `models/reputation.py` |
| Sources | Source documents and public transcripts feeding commitments | `backend/app/routers/sources.py` |
| DAO tracking | Proposals and conversion of a proposal into a source document | `backend/app/routers/dao.py` |
| Area / civic view | Activity feed and ward-level views | `backend/app/routers/area.py` |
| Reports & notifications | Report submission, in-app notifications, and optional Resend/WhatsApp/webhook delivery from an outbox | `backend/app/routers/reports.py`, `services/notification_delivery.py`, `services/notification_providers.py` |
| Deadlines | Background workers for deadline checks and reputation recompute | `backend/app/jobs/` |
| AI checks | Gemini evaluates falsifiability, extracts promises and flags contradictions (toggleable with `VOUCH_ENABLE_LLM_CHECK`) | `backend/app/services/` |
| On-chain anchoring | `VouchAnchor` stores commitment-hash Merkle roots; `VouchReputation` stores EIP-191-signed scores with on-chain verification; batch leaves are stored in Postgres and served as inclusion proofs | `contracts/contracts/`, `backend/app/routers/anchor.py` |
| Operations | Request IDs and access logs, security headers, `/health` + `/ready`, per-IP rate limits, Docker images | `backend/app/middleware/` |
| Frontend | Explore, create, commitment detail, profile, my-commitments, my-activity, saved, civic, nearby, vendors, partners, login | `frontend/src/app/` |

### Status / Roadmap

- **Contracts deploy manually.** Contracts are Hardhat projects targeting Polygon Amoy; the repository ships no deployed addresses, so `REPUTATION_CONTRACT_ADDRESS` must be filled after you deploy. The API and web app have production Dockerfiles and `docker-compose.prod.yml`.
- **Reputation bonds are off-chain.** A juror reserves part of their reputation score; an inaccurate ballot writes a negative event. No token or custody is involved.
- **Product docs are not in the repo.** `docs/` is gitignored upstream, so the PRD/TRD referenced by older documentation will not appear in a clone.
- The DAO, civic and public-figure modes share the commitment primitive but are less exercised than personal accountability.
- Scheduled jobs take a PostgreSQL advisory lock, so only one API process runs each job. Error reporting uses Sentry when `VOUCH_SENTRY_DSN` is set; rate limits move to Redis with `VOUCH_RATE_LIMIT_USE_REDIS=true`.
- AI extraction quality has a fixed case set (`backend/eval/extraction_cases.json`) and a report script (`backend/scripts/eval_extraction.py`). Re-run it after a prompt or model change; the latest report is not committed.

## Architecture

```
Vouch/
├─ backend/                     # FastAPI
│  ├─ app/
│  │  ├─ main.py                # app + /health + /ready + middleware
│  │  ├─ routers/               # commitments, milestones, evidence, jury_pool, votes,
│  │  │                         # verdict_history, sources, dao, area, reports,
│  │  │                         # notifications, users, admin, auth
│  │  ├─ models/                # SQLAlchemy: commitment, milestone, evidence, vote,
│  │  │                         # reputation, source, dao, report, notification, user
│  │  ├─ jobs/                  # deadline checker/worker, reputation recompute
│  │  ├─ services/              # AI checks, signing, anchoring
│  │  └─ auth.py, config.py, database.py
│  ├─ alembic/                  # migrations
│  ├─ tests/                    # pytest suite (milestones, sources, on-chain, audit fixes)
│  └─ requirements.txt
├─ frontend/                    # Next.js App Router + Privy
├─ contracts/                   # Hardhat: VouchAnchor.sol, VouchReputation.sol, tests
├─ docker-compose.yml           # Postgres 16 + Redis 7 (development)
└─ docker-compose.prod.yml      # API + web + Postgres + Redis
```

```mermaid
flowchart LR
    U[User] --> FE[Next.js + Privy]
    FE --> API[FastAPI]
    API --> PG[(Postgres)]
    API --> RD[(Redis)]
    API --> AI[Gemini]
    API -->|Merkle roots + signed reputation| AM[Polygon Amoy contracts]
    J[Background jobs] --> API
```

## Tech stack

| Layer | Choice |
| --- | --- |
| Frontend | Next.js (App Router), Privy auth, EAS schema reference |
| Backend | FastAPI, SQLAlchemy, asyncpg, Pydantic, APScheduler |
| Data | PostgreSQL 16, Redis 7 |
| AI | Google Gemini |
| Chain | Solidity 0.8.24, Hardhat, OpenZeppelin, Web3.py, Polygon Amoy |

## Setup

### Prerequisites

- Python 3.11+, Node.js 20+
- Docker (for Postgres + Redis) or your own instances
- A Gemini API key, a Privy app, and a wallet funded on Polygon Amoy if you deploy contracts

### Install

```bash
git clone https://github.com/ArshvirSk/Vouch.git
cd Vouch
docker compose up -d           # Postgres + Redis
```

Backend:

```bash
cd backend
python -m venv venv
source venv/Scripts/activate   # Windows; source venv/bin/activate elsewhere
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload  # http://localhost:8000
```

### Demo data

Three seed scripts fill a local database with realistic rows:

```bash
cd backend
venv/Scripts/python -m scripts.seed_demo_ward        # 15 jurors, 10 civic promises, bridging history
venv/Scripts/python -m scripts.seed_mumbai           # Mumbai wards and officials
venv/Scripts/python -m scripts.seed_civic_before_after  # before/after evidence example
```

Each script prints the handles it created. Sign in as one of them, or use
`VOUCH_DEV_AUTH=true` with the `X-Dev-User` header.

Frontend:

```bash
cd ../frontend
npm install
npm run dev
```

Contracts:

```bash
cd ../contracts
npm install
npx hardhat test
npx hardhat run scripts/deploy.cjs --network polygonAmoy
```

### Production containers

```bash
POSTGRES_PASSWORD='change-me' \
VOUCH_SECRET_KEY='replace-with-a-long-random-value' \
NEXT_PUBLIC_API_URL='https://api.example.com' \
VOUCH_CORS_ORIGINS='https://app.example.com' \
docker compose -f docker-compose.prod.yml up -d --build
```

The API container runs `alembic upgrade head` before starting. Set Privy, Gemini, Resend and chain keys through the environment (see `backend/.env.example`); do not bake secrets into the images. Resend requires a verified sender domain in production, not the onboarding address.

### Environment variables

`backend/.env` (all prefixed `VOUCH_` except the chain keys):

| Variable | Purpose |
| --- | --- |
| `VOUCH_ENVIRONMENT` | `development` or `production` |
| `VOUCH_CORS_ORIGINS` | Comma-separated allowed browser origins |
| `VOUCH_DEV_AUTH` | Development-only `X-Dev-User` auth (requires `development`) |
| `VOUCH_MODERATOR_HANDLES` | Bootstrap moderators, comma-separated handles |
| `VOUCH_VOTE_WINDOW_HOURS` | Jury voting window (default 72) |
| `VOUCH_SECRET_KEY` | Session/token signing |
| `VOUCH_DATABASE_URL` | `postgresql+asyncpg://…` |
| `VOUCH_GEMINI_API_KEY` | AI checks |
| `VOUCH_ENABLE_LLM_CHECK` | Turn the LLM checks on or off |
| `VOUCH_RATE_LIMIT_PER_MINUTE` | Per-IP default request budget (default 120) |
| `VOUCH_AUTH_RATE_LIMIT_PER_MINUTE` | Per-IP budget for `/auth` and `/reports` (default 10) |
| `VOUCH_TRUSTED_PROXY_COUNT` | Reverse proxies that append to `X-Forwarded-For`; set 1 behind one proxy |
| `VOUCH_PHONE_ENCRYPTION_KEY` | Optional phone-number encryption key; empty derives one from `VOUCH_SECRET_KEY` |
| `VOUCH_RESEND_API_KEY` | Optional Resend key for notification email |
| `VOUCH_NOTIFICATION_FROM_EMAIL` | Verified sender for notification email |
| `VOUCH_NOTIFICATION_WEBHOOK_URL` | Optional webhook for forwarding notifications |
| `VOUCH_WHATSAPP_PROVIDER` | `twilio` or `meta`; leave unset to disable WhatsApp |
| `VOUCH_WHATSAPP_FROM` | Twilio sender or Meta phone number ID |
| `VOUCH_TWILIO_ACCOUNT_SID` | Twilio account SID |
| `VOUCH_TWILIO_AUTH_TOKEN` | Twilio auth token |
| `VOUCH_META_WHATSAPP_TOKEN` | Meta Cloud API access token |
| `VOUCH_META_WHATSAPP_PHONE_ID` | Meta Cloud API phone number ID |
| `PRIVATE_KEY` | Backend signer for reputation attestations and anchoring |
| `POLYGON_AMOY_RPC_URL` | RPC endpoint |
| `REPUTATION_CONTRACT_ADDRESS` | Deployed `VouchReputation` address |

`frontend/.env.local`: `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_PRIVY_APP_ID`, `NEXT_PUBLIC_VOUCH_SCHEMA_UID`.

## API

The API is grouped by router: commitments, milestones, evidence, jury pool, jury invites, bridging, votes, verdict history, sources, DAO, area, reports, notifications, users and auth, plus `/health`.

| Method | Route | Purpose |
| --- | --- | --- |
| POST | `/commitments` | Create a commitment |
| GET | `/commitments`, `/commitments/{id}` | List and fetch |
| PATCH | `/commitments/{id}` | Edit an open commitment (author) |
| DELETE | `/commitments/{id}` | Delete an open commitment (author) |
| POST | `/commitments/{id}/evidence` | Submit evidence |
| GET | `/commitments/{id}/evidence` | Evidence list |
| POST | `/commitments/{id}/jury-pool` | Join a jury, optionally with a reputation stake |
| GET | `/commitments/{id}/jury-pool` | Jury composition |
| GET | `/commitments/{id}/anchor-proof` | Merkle inclusion proof for an anchored commitment |
| POST/GET | `/commitments/{id}/milestones` | Milestone CRUD and submission |
| POST | `/dao/proposals`, `GET /dao/proposals` | DAO tracking |
| GET | `/area/activity`, `/area/wards` | Civic views |
| GET | `/users/me/export` | Download the signed-in user's data |
| DELETE | `/users/me` | Delete the account and erase its identifiers |
| GET | `/health`, `/ready` | Liveness and database readiness |
| GET | `/metrics` | Prometheus counters for requests and scheduled jobs |

## Testing

```bash
cd backend
pytest
```

`backend/tests/` covers milestones, milestone persistence, sources, bridging, rate limits, observability, anchor proofs and the on-chain phase; `contracts/` has its own Hardhat test setup (`npm test` or `npx hardhat test`). GitHub Actions applies migrations to a clean Postgres database, runs the backend suite, builds the frontend and runs the Hardhat tests on every push and pull request.

Browser checks live in `frontend/e2e`: layout at three widths and three locales, the signed-in pages, author edit/delete controls, and an accessibility baseline. Run them with `cd frontend && npm run test:ui`.

`e2e/live.spec.ts` is the only run without API mocks. It needs Postgres, the API and the web app running, with the demo ward seeded. Use `npx playwright test -c playwright.live.config.ts` in `frontend/`; the `e2e-live` CI job does these steps on every push and pull request. That job starts the API and the web app in the same step as the test, so the servers stay up for the whole run.

### Security scans

`.github/workflows/security.yml` runs on every push to `main`, on every pull request, and every Monday at 05:17 UTC.

- **Committed keys.** gitleaks reads every commit and fails the run when it finds a key or token. The current history is clean.
- **Known vulnerabilities.** `pip-audit` reads the installed API packages, and `npm audit` reads the web app and contract lock files. The scans only write reports; `ops/audit_gate.py` reads them and fails the job on a finding that is not in `ops/audit-baseline.json`. The full reports are saved as an artifact.

The baseline is the reviewed list of advisories we know about and cannot patch in place yet. Add an id to it only in a pull request that says why the finding is safe; remove ids the gate reports as gone. For Python, any new advisory fails, because `pip-audit` has no severity levels. To rebuild the list after a review, run `python ops/audit_gate.py --baseline ops/audit-baseline.json --npm frontend=<report> --npm contracts=<report> --pip <report> --write-baseline`.

Monitoring, alert rules and the restore drill are in `OPERATIONS.md`.

### Local end-to-end

For a local civic jury run without Privy, start the API with development auth and seed users through the helper script:

```bash
cd backend
VOUCH_DEV_AUTH=true VOUCH_ENVIRONMENT=development uvicorn app.main:app --reload
# in another terminal
python scripts/e2e_civic.py
```

The script creates the resident, official and ward jurors, then drives create → pool → vote → verdict over HTTP using `X-Dev-User`. `X-Dev-User` is ignored unless both `VOUCH_DEV_AUTH=true` and `VOUCH_ENVIRONMENT=development` are set.

## Status

The commitment/evidence/jury/reputation loop is implemented across API, workers and contracts, and the chain side stores both Merkle roots and signed reputation. Real use needs a deployed contract, seeded juries and an evaluation of the AI extraction, none of which are included.

## License

MIT. See [LICENSE](LICENSE).

---

Built by [Arshvir Singh Kalsi](https://github.com/ArshvirSk)
