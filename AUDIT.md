# Vouch Route and Page Audit

**Audit date:** 2026-12-09  
**Scope:** every HTTP route registered by the FastAPI app and every page route under `frontend/src/app`.  
**Sources:** `backend/app/main.py`, `backend/app/routers/*.py`, `frontend/src/app/**/page.tsx`.

**Counts:** 62 API endpoints (59 router endpoints plus `/health`, `/ready` and `/metrics`) and 14 page routes.

## Access key

- **Public** — no sign-in required.
- **User** — a valid signed-in user token is required.
- **Moderator** — a signed-in user with `is_moderator` is required.
- **Owner** — the commitment author or accountable party.
- **Juror** — a seated juror for that commitment.
- **Privy token** — a verified Privy JWT is required.

## Frontend pages

| Route | Access | Purpose | Main actions and data |
|---|---|---|---|
| `/` | Public | Home feed for recent commitments. Shows the hero, location prompt, category/status filters, and the right rail. | Loads `GET /commitments`; filters by category or status. Right rail shows quick create, impact, and ward activity. |
| `/civic` | Public | Civic promises made by public representatives and verified by ward residents. | Reuses the commitment list with `category=civic`. |
| `/vendors` | Public | Contractor and service promises verified by customers. | Reuses the commitment list with `category=vendor`. |
| `/explore` | Public | Search and browse public pledges. | Uses `GET /commitments?public=true&q=...`; search text is stored in the URL query. |
| `/nearby` | Public | Map and feed of commitments around the selected area. | Uses `GET /area/activity` with a wider radius, then shows map pins and commitment cards. |
| `/create` | User | Step-by-step commitment creation. | Collects title, condition, deadline, jurors, official details, and review. Calls `POST /commitments`; supports `?type=civic` and `?type=vendor`. |
| `/commitment/[id]` | Public; actions need User/Juror | Commitment detail page. Shows verdict, condition, deadline, evidence, milestones, jury pool, votes, save control, and appeal control. | Calls commitment, evidence, jury-pool, vote, milestone, saved, and appeal endpoints. Civic commitments use the enriched civic layout. |
| `/profile/[handle]` | Public; owner controls need User | Public profile and reputation page. Shows reputation, streak, kept promises, jury accuracy, trend, commitment history, juror history, and wallet controls. | Calls `GET /users/{handle}`, reputation history, and user commitments. Owner can update ward and mint/export a reputation attestation. |
| `/partners/[handle]` | Public | Shared accountability page for a user's jurors and partners. | Reads `GET /users/{handle}/partners` and shows each partner's shared, kept, and broken counts plus reputation. |
| `/my-commitments` | User | Commitments the signed-in user authored or is accountable for. | Calls `GET /users/{handle}/commitments`; links each item to its detail page. |
| `/my-activity` | User | The signed-in user's votes, evidence, and reputation changes. | Calls `GET /users/{handle}/activity`; tabs for votes, evidence, and reputation. |
| `/saved` | User | Commitments the signed-in user saved for later. | Calls `GET /saved`; links each item to its detail page. |
| `/dao` | Public list; User import; Moderator conversion | DAO proposal ingestion page. | Lists proposals, imports a proposal, and pushes a proposal into the source/moderation queue. Uses `GET/POST /dao/proposals` and `POST /dao/proposals/{id}/to-source`. |
| `/moderation` | Moderator | Moderation queue for sources, AI extractions, contradictions, and user reports. | Lists and reviews sources, runs extraction, approves or rejects extractions, reviews contradiction flags, and resolves reports. |

The shared `frontend/src/app/layout.tsx` wraps every page with the app shell, auth provider, and global styles. It is a layout, not a page route.

## Backend API routes

### System

| Method | Path | Access | Purpose |
|---|---|---|---|
| `GET` | `/health` | Public | Liveness probe. Returns API status and version. |
| `GET` | `/ready` | Public | Readiness probe. Runs `SELECT 1` against the database and returns ready only when the database responds. |
| `GET` | `/metrics` | Public | Prometheus counters for HTTP requests and scheduled job runs. |

### Commitments

| Method | Path | Access | Purpose |
|---|---|---|---|
| `POST` | `/commitments` | User | Create a personal, civic, or vendor commitment. Runs the falsifiability check, validates the deadline and jurors, computes the content hash, assigns jurors, and sends invitations. |
| `GET` | `/commitments` | Public | List and filter commitments by author, status, category, ward, search text, and public flag. Supports `limit` and `offset`. |
| `GET` | `/commitments/{commitment_id}` | Public | Return one commitment with author, juror count, evidence count, vote count, and civic metadata. |
| `PATCH` | `/commitments/{commitment_id}` | Owner | Edit title, description, condition, or deadline while the commitment is open and unanchored. Recomputes the content hash. |
| `DELETE` | `/commitments/{commitment_id}` | Owner | Delete an open commitment with no evidence, votes, or milestones. Removes its seats and saved entries. |
| `POST` | `/commitments/{commitment_id}/appeal` | Owner | Re-open a disputed verdict for one fresh jury vote. Clears old ballots, sets a new voting window, and notifies seated jurors. |

### Evidence

| Method | Path | Access | Purpose |
|---|---|---|---|
| `POST` | `/commitments/{commitment_id}/evidence` | User | Submit text or link evidence before the deadline, with a one-hour grace window. Moves an open commitment to `evidence_submitted`. |
| `GET` | `/commitments/{commitment_id}/evidence` | Public | List evidence for a commitment in submission order. |

### Votes and juries

| Method | Path | Access | Purpose |
|---|---|---|---|
| `POST` | `/commitments/{commitment_id}/vote` | Juror | Cast one vote (`met`, `broken`, or `abstain`). Triggers resolution when every seated juror has voted. |
| `GET` | `/commitments/{commitment_id}/votes` | Public | List votes after resolution. Votes stay hidden while voting is open to prevent groupthink. |
| `GET` | `/commitments/{commitment_id}/jury-pool` | Public; signed-in users get membership data | Return pool size, target size, membership, stake, available reputation, and ward eligibility. |
| `POST` | `/commitments/{commitment_id}/jury-pool` | User | Join a public jury pool. Checks ward eligibility and reserves an optional off-chain reputation bond. |
| `GET` | `/commitments/{commitment_id}/verdict-history` | Public | Return append-only tally snapshots for the verdict-over-time chart. Supports `limit`. |
| `GET` | `/commitments/{commitment_id}/bridging` | Public | Return the latest cross-cluster bridging result and its history: applied flag, cluster count, winning clusters, reason, and per-cluster vote split. |
| `GET` | `/commitments/{commitment_id}/jury/invite` | User | Return the signed-in juror's invite status and whether they can vote. |
| `POST` | `/commitments/{commitment_id}/jury/respond` | User | Accept or decline a jury invite. Only accepted jurors can vote. |
| `POST` | `/commitments/{commitment_id}/jury/invite` | Owner | Invite a replacement after a juror declines. Public juries are filled from the pool instead. |

### Milestones

| Method | Path | Access | Purpose |
|---|---|---|---|
| `POST` | `/commitments/{commitment_id}/milestones` | Owner or Moderator | Add a milestone while the commitment is open, awaiting evidence, or in verification. |
| `GET` | `/commitments/{commitment_id}/milestones` | Public | List milestones with weighted progress and verified/total counts. |
| `PATCH` | `/commitments/{commitment_id}/milestones/{milestone_id}` | Owner or Moderator | Edit a pending milestone. |
| `DELETE` | `/commitments/{commitment_id}/milestones/{milestone_id}` | Owner or Moderator | Delete a pending milestone. |
| `POST` | `/commitments/{commitment_id}/milestones/{milestone_id}/submit` | Owner | Mark a pending or submitted milestone as submitted for verification. |
| `POST` | `/commitments/{commitment_id}/milestones/{milestone_id}/verify` | Juror or Moderator | Confirm a submitted milestone or send it back to pending. The author cannot verify their own milestone. |

### Anchoring

| Method | Path | Access | Purpose |
|---|---|---|---|
| `GET` | `/commitments/{commitment_id}/anchor-proof` | Public | Return the stored Merkle leaf, sibling proof, batch root, and transaction hash for on-chain inclusion verification. |

### Users

| Method | Path | Access | Purpose |
|---|---|---|---|
| `GET` | `/users/me` | User | Return the signed-in user's own profile. |
| `PATCH` | `/users/me` | User | Update the signed-in user's ward. A ward is required to join a ward-bound civic jury. |
| `GET` | `/users/me/export` | User | Download the signed-in user's profile, promises, votes, evidence and reputation as JSON. |
| `DELETE` | `/users/me` | User | Delete the account: erase handle, email, phone, wallet and login, revoke open jury seats, void their live ballots and keep public promises without an identity. |
| `GET` | `/users/search?q=...` | Public | Search handles with a minimum two-character query and return up to five matches. |
| `GET` | `/users/{handle}` | Public | Return a public profile with commitment, jury, partner, evidence, and reputation statistics. |
| `GET` | `/users/{handle}/reputation-history` | Public | List reputation events with pagination. |
| `GET` | `/users/{handle}/activity` | Public | Return resolved votes, evidence, and reputation events. In-progress votes stay hidden. |
| `GET` | `/users/{handle}/commitments` | Public | List commitments authored by or assigned to the user, with pagination. |
| `GET` | `/users/{handle}/partners` | Public | List jurors who served on this user's commitments, with shared, kept, and broken counts. |

### Notifications and saved items

| Method | Path | Access | Purpose |
|---|---|---|---|
| `GET` | `/notifications` | User | List the current user's unread notifications with pagination. |
| `POST` | `/notifications/{notification_id}/read` | User | Mark one of the current user's notifications as read. |
| `GET` | `/saved` | User | List the current user's saved commitments. |
| `GET` | `/saved/{commitment_id}` | User | Return whether the current user saved a commitment. |
| `POST` | `/saved/{commitment_id}` | User | Save a commitment. Repeated saves are idempotent. |
| `DELETE` | `/saved/{commitment_id}` | User | Remove a saved commitment. |

### Reports

| Method | Path | Access | Purpose |
|---|---|---|---|
| `POST` | `/reports` | User | Report a commitment for spam or abuse. |
| `GET` | `/reports` | Moderator | List the report queue, optionally filtered by status. Capped at 200 rows. |
| `POST` | `/reports/{report_id}/resolve` | Moderator | Record a decision: `reviewed`, `dismissed`, or `action_taken`. |

### Sources, extractions, and contradictions

| Method | Path | Access | Purpose |
|---|---|---|---|
| `POST` | `/sources` | User | Submit a public statement to the moderation queue. |
| `GET` | `/sources` | Public | List the source queue with status filtering and pagination. |
| `POST` | `/sources/{source_id}/extract` | Moderator | Run LLM extraction. Pending extractions are replaced; approved history is kept. |
| `POST` | `/sources/{source_id}/review` | Moderator | Approve or reject a source document. |
| `POST` | `/sources/{source_id}/extractions/{extraction_id}/review` | Moderator | Approve an extracted commitment and publish it, or reject it. Approval can also create contradiction flags. |
| `GET` | `/contradictions` | Public | List contradiction flags with status filtering and pagination. |
| `POST` | `/contradictions/{flag_id}/review` | Moderator | Confirm or dismiss an AI-flagged contradiction. |

### DAO ingestion

| Method | Path | Access | Purpose |
|---|---|---|---|
| `POST` | `/dao/proposals` | User | Import a DAO proposal. The `(dao_name, external_id)` pair makes the import idempotent. |
| `GET` | `/dao/proposals` | Public | List imported proposals with status filtering and pagination. |
| `POST` | `/dao/proposals/{proposal_id}/to-source` | Moderator | Convert a proposal into a source document for extraction and moderation. Idempotent. |

### Area and auth

| Method | Path | Access | Purpose |
|---|---|---|---|
| `GET` | `/area/activity` | Public | Return ward, pincode, or geo-scoped counts and map pins for civic and vendor commitments. |
| `GET` | `/area/wards` | Public | Return the supported pilot wards, their centroids, and pincodes. |
| `POST` | `/auth/sync` | Privy token | Verify a Privy JWT and create or return the matching local user. The JWT subject is the only lookup key. |

### Moderation jobs

| Method | Path | Access | Purpose |
|---|---|---|---|
| `POST` | `/admin/run-jobs` | Moderator | Run deadline checks, reputation recompute, and notification delivery. |
| `POST` | `/admin/run-phase5-jobs` | Moderator | Run public jury selection and commitment anchoring. |
| `POST` | `/admin/run-phase3-jobs` | Moderator | Run reputation attestation anchoring and milestone checks. |

FastAPI also exposes the default documentation routes `/docs`, `/redoc`, and `/openapi.json`. They are framework routes, not application features.

## Background jobs (not HTTP routes)

These jobs run on the scheduler in `backend/app/main.py`:

| Job | Interval | Purpose |
|---|---|---|
| Deadline worker | 5 minutes | Moves commitments through evidence and voting windows, resolves expired juries, and updates deadlines. |
| Jury selection | 15 minutes | Seats jurors for public commitments that are ready for verification. |
| Commitment anchoring | 60 minutes | Builds a Merkle batch and anchors unanchored commitment hashes. |
| Reputation anchoring | 60 minutes | Recomputes reputation and publishes signed attestations. |
| Milestone check | 30 minutes | Sends milestone due notices and updates milestone state. |
| Notification delivery | 2 minutes | Drains the notification outbox through Resend or a webhook. |

## Route-level findings

1. **Editing and deleting are limited.** `PATCH /commitments/{id}` and `DELETE /commitments/{id}` exist for the author while the commitment is open, unanchored, and has no evidence, votes, or milestones. Anything already judged or anchored stays for the audit trail.
2. **Hindi and Marathi copy needs native review.** See `TRANSLATION_REVIEW.md`.
3. **WhatsApp delivery is off by default.** Set the provider and credentials from `backend/.env.example` to enable it.
4. **License is MIT.** See `LICENSE`.

## Verification note

This file is an inventory, not a runtime test. The endpoint list comes from the registered routers and decorators. The page list comes from `page.tsx` files. The project test suite and production build were run separately; this audit did not call every endpoint.
