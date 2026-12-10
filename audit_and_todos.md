# Vouch Platform Audit & Remaining Tasks

## 1. Remaining Platform Features (Roadmap)
Based on the Product Requirements Document (PRD), the platform is currently at Phase 2 (Personal MVP). The following major phases and features are remaining to complete the full platform vision:

### Phase 3: Governance Accountability Skin
- [x] **Jury Mechanics:** Token/stake-weighted jury selection from open pools is implemented (`JuryPool` model, `POST /commitments/{id}/jury-pool`, stake-weighted selection in `backend/app/tasks/jury_selection.py`, scheduled + manually triggerable via `POST /admin/run-phase5-jobs`).
- [x] **On-chain Data Ingestion:** DAO proposals import idempotently via `POST /dao/proposals` (unique per `(dao_name, external_id)`), and moderators push them into the Phase 4 pipeline with `POST /dao/proposals/{id}/to-source` — so DAO promises get the same Gemini extraction → review → publication → contradiction-check flow (`backend/app/routers/dao.py`, `dao_proposals` table).
- [x] **Milestone Tracking:** Link commitments to specific roadmap items with ongoing milestone checks.
- [x] **On-chain Reputation:** Reputation scores are published natively on Polygon Amoy via the new `VouchReputation.sol` contract — the backend signs `keccak256(abi.encode(user, score, observedAt))` (EIP-191) and `attestReputation` stores the score + signature; anyone can verify the attestation on-chain (`verifyAttestation`). Users need a linked wallet; the job recomputes scores then attests changed ones hourly and via `POST /admin/run-phase3-jobs` (`backend/app/tasks/anchor_reputation.py`). Commitment-hash batch anchoring (with on-chain Merkle inclusion proofs via `verifyInclusion`) is supported in the same contract. Jurors can bond available off-chain reputation when joining a pool (`stake_amount`); an inaccurate ballot writes a `jury_stake_slashed` event and stores `jury_pools.stake_slashed`, while accurate/abstaining ballots release the bond. No token or custody is involved.

### Phase 4: Public-Figure Accountability Skin
- [x] **Commitment Sourcing:** Manual submission queues and moderation tooling for statements from news/media — `POST /sources` submits, `GET /sources` is the public queue, `POST /sources/{id}/extract` + review endpoints are the moderator tooling (`backend/app/routers/sources.py`). Moderators are bootstrapped via the `VOUCH_MODERATOR_HANDLES` env list and the `is_moderator` user flag.
- [x] **NLP Extraction:** Automated LLM-assisted extraction of commitments from public transcripts — `LLMEngine.extract_commitments` (Gemini structured output) pulls concrete promises with a falsifiable reformulation, suggested deadline, and confidence score; approved extractions publish as public commitments with an open jury pool.
- [x] **Contradiction Detection:** AI-assisted flagging — `LLMEngine.find_contradictions` compares a new statement against the subject's recent public commitments; runs automatically when an extraction is published, flags land in `contradiction_flags` with `open` status for community/moderator review (`GET /contradictions`, `POST /contradictions/{id}/review`).
- [x] **Open Juries:** Reputation-weighted jury pools — selection weights each pool member by `stake + sqrt(reputation)` (squashed so whales can't fully dominate, floored so everyone keeps a chance), with a pool-quorum gate (60% of target size, min 3) before a jury is seated. Accurate past jurors are drawn preferentially, raising the cost of brigading with fresh accounts (`backend/app/services/jury_weighting.py`, `backend/app/tasks/jury_selection.py`).

### P2 Production Readiness (2026-12-08)
- [x] **Operational surface:** request IDs and access logs, security headers, `/ready` (DB check) alongside liveness-only `/health`.
- [x] **Abuse controls:** per-IP default and sensitive (`/auth`, `/reports`) rate-limit buckets; documented as in-process and Redis-bound for multi-instance.
- [x] **External notifications:** optional Resend email or webhook delivery from a notification outbox, with per-notification delivery state and retry.
- [x] **Deployable artifacts:** non-root backend/frontend Dockerfiles and `docker-compose.prod.yml`, with migrations run before API start.
- [x] **List bounds:** limit/offset caps on notifications, reputation history, user commitments and verdict history.
- [x] **Accessibility baseline:** skip link, `main` landmark, labelled search, exposed menu state and focus-visible styles.
- [~] **License:** `LICENSE` is now an explicit placeholder. The owner must choose a license; no license was selected in code.

### India PRD Gap Closure (2026-12-09)
- [x] **Bridging verification:** civic verdicts now require support from at least two dissimilar voting clusters. Past ballots build a pairwise agreement matrix (minimum 3 shared ballots), average-linkage clustering groups jurors, cold start falls back to majority, and every civic result is stored in `bridging_results` and served by `GET /commitments/{id}/bridging`. Personal and vendor commitments keep the majority rule.
- [x] **Private jury invites:** `commitment_jurors.invite_status` is pending/accepted/declined. Jurors accept or decline through `POST /commitments/{id}/jury/respond`; only accepted jurors vote, quorum counts accepted seats, and authors can invite replacements after a decline. Invite notifications carry a commitment deep link.
- [x] **India notification channels:** users have `preferred_channel`, `locale`, and `phone_number`. The outbox supports Resend, Twilio or Meta WhatsApp Cloud API, and a generic webhook. WhatsApp is off by default and needs env credentials.
- [x] **Hindi and Marathi:** the frontend has an EN/HI/MR locale provider. Shell, home feed, civic/vendor tabs, create flow, commitment page, jury voting, and invite/bridging text are extracted. Machine drafts are listed in `TRANSLATION_REVIEW.md`; user-generated content is not translated.
- [x] **Cleanup:** removed the stale `check-contradictions` docstring, removed the legacy Supabase `/login` page, added `GET /users/{handle}/partners` plus a real partner list UI, and added a `LICENSE` placeholder.
- [ ] **Native translation review:** Hindi and Marathi are drafts only.
- [ ] **License choice:** owner decision; the placeholder grants no rights.

**Source note:** `vouch-india-prd.md` was not present in the repository during this pass. The task text and the existing audit files were used as the requirement source.

### Reputation and Moderation (voided votes, quorum loss)
- **Voided ballots earn no reputation.** Moderation now voids a ballot instead of deleting it. `confirm_sybil` and `suspend_accounts` set `voided_at`, `voided_by` and `void_reason`, revoke the seat, and delete any `jury_accurate`, `jury_inaccurate` or `jury_stake_slashed` events for those jurors on the affected commitments. The affected users' scores are recomputed after the change. Nothing is written for the voided ballot itself; it never reaches a tally.
- **Quorum loss does not penalize the author.** When voiding or a decline drops a jury below quorum, recovery fills the seats from the pool, then extends the voting window once by `VOUCH_VOTE_WINDOW_HOURS` (default 72) and notifies the author and every seated juror. If the jury is still short after that, the commitment resolves as `disputed` with reason `quorum_lost`. That path writes no `commitment_broken` event and does not reset the author's streak. `recompute_reputation` counts only met, broken and expired commitments in the completion percentage, so a disputed commitment leaves the author's score unchanged. Jurors who voted before the collapse also get no event.
- **Open question:** a disputed `quorum_lost` verdict can be appealed once, and the appeal reuses the same seats. A jury that lost quorum cannot be repaired by an appeal; the appeal will fail at quorum check or resolve disputed again.

### Bridging Limits
- **Eligibility does not change the raw majority.** Age, reputation, resolved-vote floors and moderation exclusions remove jurors only from cross-cluster support. Their ballots still count in the underlying met/broken total. A pilot can therefore show `met` while bridging reports cold start or ineligible jurors. That is a majority label, not a verified cross-cluster result.
- **Cluster quality falls sharply with noise.** With the chosen threshold 0.65 and min_shared 3, ARI at 50% coverage is about 0.80 at 10% noise, but about 0.12 at 30% noise; at 70% coverage it is 0.97 and 0.17. At 30% noise recovery is near chance, and with 20% swing jurors about 65% of them join a bloc at 50% coverage. Do not describe clustering as reliable above roughly 20% ballot noise.
- **Cold start is the normal pilot state.** At 10% coverage each juror casts at most 3 of 30 ballots, so pairs rarely reach min_shared 3. The result is the ordinary majority with `reason=insufficient_history`. At 25% coverage baseline ARI is about 0.36 and 28% of jurors stay unclustered. Pilots need shared resolved history before bridging means anything.
- **The same-window flag is a signal, not proof.** It flags accounts created close together, including aged accounts mixed into a fresh bloc. A patient attacker can age accounts and spread history; that is why disagreement must span at least two weeks.
- **What is still unverified.** No PostgreSQL server or Docker daemon was available, so no upgrade/downgrade run was executed. Cluster results use synthetic ballots, not production jurors. The moderation actions are tested on SQLite, not a live database. Suspension blocks new pool joins and selection, but it does not revoke tokens or remove an already seated juror. `confirm_sybil` excludes accounts from future cluster support but does not recompute old bridging results.

### Out of Scope (Deprioritized)
- **Mobile App:** The PRD mentions React Native for mobile check-ins and notifications. This is currently out of scope and deprioritized so we can focus on core web functionality.

---

## 2. Codebase Cracks and Openings (Audit / To-Do) — Status: RESOLVED 2026-09-25

### AI & LLM Services — FIXED
- **`backend/app/services/falsifiability.py`**: No longer a stub. It now runs a deterministic heuristic pre-check (rejects conditions without measurable numbers / minimum length) and delegates to the shared `LLMEngine` (`backend/app/services/llm.py`) when `VOUCH_ENABLE_LLM_CHECK=true` and `VOUCH_GEMINI_API_KEY` are set. The misleading `"Mocked — real LLM falsifiability check not wired."` reason is gone; the LLM-disabled path returns `"Heuristic check passed (LLM check disabled)."`. The commitments router uses this unified entrypoint.
- **`backend/app/services/llm.py`**: Unified with the rest of the app. It now returns the shared `app.schemas.FalsifiabilityResult` (with `is_falsifiable` / `reason` / optional `suggested_rewrite`), uses it directly as the Gemini structured-output schema, and is configurable via `VOUCH_LLM_MODEL` (default `gemini-3.5-flash`; Google closed `gemini-2.5-flash` to new API accounts). The only "mock" remaining is the intentional fail-open when LLM checks are disabled by configuration, and the fail-open on Gemini outage (by design, so users aren't blocked).
- Verified by `backend/tests/test_audit_fixes.py` (heuristic rejects vague conditions; no mock strings) and an in-process API smoke test (vague condition → 422 with actionable reason).

### Blockchain & Web3 — FIXED
- **Merkle Tree Anchoring (`backend/app/tasks/anchor.py`)**: The naive "hash all hashes together" approach was replaced with a real binary Merkle tree (keccak256 pairing to match `VouchReputation.verifyInclusion`, last-leaf padding for odd levels). Leaves are persisted durably in `anchor_batches` (root, tx hash, leaves) and served by `GET /commitments/{id}/anchor-proof`; `backend/scratch/anchor_log.json` remains a human-readable backup only. Root construction and proofs are unit-tested (`_build_merkle_root`, `build_merkle_proof`), including padding, ordering, and single-leaf cases. Anchoring is wired into the APScheduler (hourly) and `POST /admin/run-phase5-jobs`.
- **EAS Integration (`frontend/src/lib/eas.ts`)**: The schema UID is no longer hardcoded. `VOUCH_SCHEMA_UID` is read from `NEXT_PUBLIC_VOUCH_SCHEMA_UID` (zero-UID dev fallback). `frontend/scripts/registerSchema.js` is now a complete, working script that registers the `"uint256 reputationScore, string handle"` schema on Base Sepolia via the EAS SDK and prints/saves the UID (previously it was a stub full of unanswered comments). The profile page refuses to attest with a clear error while the schema is unregistered (`isSchemaRegistered` guard).
  - To go live: fund a Base Sepolia wallet → `cd frontend && DEPLOYER_PRIVATE_KEY=0x... node scripts/registerSchema.js` → copy the printed UID into `frontend/.env.local`.

### Data Validation — FIXED
- **Jury Size Validation (`backend/app/schemas/__init__.py`)**: The TODO is implemented. `CommitmentCreate` now has a `model_validator` that enforces private commitments to name exactly 2–5 jurors and public commitments to declare `jury_pool_size` (≥ 3). Covered by unit tests and verified end-to-end through the API (422 with clear messages).

### Additional Issues Found & Fixed During This Pass
- **Broken imports**: `backend/app/tasks/anchor.py` and `jury_selection.py` imported `app.db.session` (nonexistent module) — both tasks crashed on import. They now use the app's real `AsyncSessionLocal` from `app.database`.
- **Background jobs never scheduled**: the anchoring and public-jury-selection jobs were dead code. They now run on the APScheduler (`jury_selection` every 15 min, `anchor_batch` hourly) and can be triggered manually via `POST /admin/run-phase5-jobs`.
- **Jury selection gating**: selection now only picks pools for public commitments past their deadline in `open`/`evidence_submitted` state (previously every public commitment, even unexpired ones, was processed on every tick), and duplicate juror assignment is prevented by the existing unique constraint.
- **Dependency drift**: `backend/requirements.txt` was missing `web3`, `google-genai`, `APScheduler`, and `PyJWT` (all imported by the code). All dependencies are now pinned (matching the verified local venv versions), and `pytest`/`pytest-asyncio` are included for the new test suite.
- **Frontend build broken**: fixed five pre-existing TypeScript errors that failed `next build` — wrong Privy provider call (`getEthereumProvider` + `BrowserProvider` instead of removed `getEthersProvider`), wrong Privy embedded-wallets config shape, attesting against `stats.reputation_score` (field lives on `user`), BigInt literal below ES2020 target, and a missing `User` interface in `lib/api.ts`.

### Verification Performed
- `python -m pytest tests/test_audit_fixes.py` → 16/16 passed (Merkle tree, schema validator, falsifiability heuristic).
- Full app import check → 21 routes registered, all schedulers wired.
- In-process API smoke test via FastAPI `TestClient` → jury-size and falsifiability validation return proper 422s; `/health` OK.
- `next build` → compiles cleanly, all 8 routes build, TypeScript passes.
- Phase 4 additions: `pytest tests/` → 32 passed (incl. extraction/contradiction schemas, disabled-LLM fail-closed, moderator guard); live Gemini end-to-end check confirmed extraction pulls only concrete promises (ignored fluff sentences) and contradiction detection flags only the genuinely reversed commitment; `alembic heads` → single head `a7f3d2c91e04` with 6 new `/sources` + `/contradictions` routes registered.
- Phase 3 additions: `npx hardhat test` → 14/14 passed (attestation sign/verify/tamper-reject, non-owner rejection, batch anchoring, fixed-order Merkle inclusion proofs — matching the backend builder exactly); `pytest tests/` → 43 passed (attestation digest/signature roundtrip vs the contract encoding, jury weighting math incl. sqrt squashing and no-replacement draws); app imports with 30 routes; `alembic heads` → single head `c4d8e5f2a9b1`; `next build` still clean. Note: hardhat config converted to `.cjs` (ESM package.json), solc bumped to 0.8.28 with `cancun` EVM target for OZ v5.6 (`mcopy`), `@openzeppelin/contracts` added as a dev dependency.
