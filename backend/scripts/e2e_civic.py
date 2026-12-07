#!/usr/bin/env python
"""End-to-end civic flow against a local API.

Prerequisites:
  docker compose up -d
  alembic upgrade head
  VOUCH_DEV_AUTH=true VOUCH_ENVIRONMENT=development uvicorn app.main:app

The script seeds unique users directly into the local database, then drives
the whole flow over HTTP with X-Dev-User headers:

  create civic promise -> ward-bound pool -> jury selection -> milestone
  verification -> votes -> MET verdict -> saved/search/report
  -> tied verdict -> appeal -> re-vote -> MET verdict.

It never touches a remote database: VOUCH_DATABASE_URL_SYNC must point at
the local docker Postgres (the default below).
"""

import datetime as dt
import os
import sys
import time
import uuid

import httpx
import psycopg

API = os.getenv("VOUCH_API_URL", "http://127.0.0.1:8000").rstrip("/")
DB = os.getenv(
    "VOUCH_DATABASE_URL_SYNC",
    "postgresql://vouch:vouch_dev_password@localhost:5432/vouch",
)
WARD = "Ward 12"
OTHER_WARD = "Ward 99"


class Failure(Exception):
    pass


def check(resp: httpx.Response, expected: int, label: str):
    if resp.status_code != expected:
        raise Failure(
            f"{label}: expected HTTP {expected}, got {resp.status_code}: {resp.text[:600]}"
        )
    return resp.json() if resp.content else None


def headers(handle: str) -> dict:
    return {"X-Dev-User": handle}


def seed_users() -> dict[str, str]:
    run = str(int(time.time()))
    specs = [
        (f"e2e_resident_{run}", WARD, False),
        (f"e2e_official_{run}", WARD, True),
        (f"e2e_juror1_{run}", WARD, False),
        (f"e2e_juror2_{run}", WARD, False),
        (f"e2e_juror3_{run}", WARD, False),
        (f"e2e_outsider_{run}", OTHER_WARD, False),
    ]
    handles = [s[0] for s in specs]

    with psycopg.connect(DB, autocommit=True) as conn:
        for handle, ward, is_mod in specs:
            conn.execute(
                """
                INSERT INTO users
                  (handle, email, auth_provider, ward, is_moderator,
                   reputation_score, current_streak, longest_streak)
                VALUES (%s, %s, 'dev', %s, %s, 0, 0, 0)
                ON CONFLICT (handle) DO UPDATE SET
                  ward = EXCLUDED.ward,
                  is_moderator = EXCLUDED.is_moderator,
                  reputation_score = 0,
                  current_streak = 0,
                  longest_streak = 0
                """,
                (handle, f"{handle}@e2e.local", ward, is_mod),
            )
        rows = conn.execute(
            "SELECT handle, id FROM users WHERE handle = ANY(%s)", (handles,)
        ).fetchall()

    return {handle: str(user_id) for handle, user_id in rows}


def force_deadline_past(commitment_id: str) -> None:
    with psycopg.connect(DB, autocommit=True) as conn:
        conn.execute(
            "UPDATE commitments SET deadline = now() - interval '1 minute' "
            "WHERE id = %s",
            (uuid.UUID(commitment_id),),
        )


def create_civic(client: httpx.Client, resident: str, official: str, token: str) -> dict:
    payload = {
        "title": f"Repair 40 streetlights on 5th Main ({token})",
        "description": "Ward residents reported dark stretches after 8pm.",
        "measurable_condition": (
            "All 40 streetlights on 5th Main are working by 2026-12-31, "
            "verified by dated photos."
        ),
        "deadline": (
            dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=14)
        ).isoformat(),
        "juror_handles": [],
        "category": "civic",
        "official_name": official,
        "official_role": "Ward Councillor",
        "ward": WARD,
        "source_type": "crowd",
        "is_public": True,
        "jury_pool_size": 3,
    }
    return check(
        client.post(f"{API}/commitments", headers=headers(resident), json=payload),
        201,
        f"create civic commitment {token}",
    )


def join_pool(
    client: httpx.Client,
    commitment_id: str,
    handles: list[str],
    stakes: dict[str, float] | None = None,
) -> None:
    for handle in handles:
        check(
            client.post(
                f"{API}/commitments/{commitment_id}/jury-pool",
                headers=headers(handle),
                json={"stake_amount": (stakes or {}).get(handle, 0)},
            ),
            201,
            f"join pool as {handle}",
        )


def open_voting(client: httpx.Client, commitment_id: str, official: str) -> None:
    force_deadline_past(commitment_id)
    check(
        client.post(f"{API}/admin/run-jobs", headers=headers(official)),
        200,
        "run deadline jobs",
    )
    check(
        client.post(f"{API}/admin/run-phase5-jobs", headers=headers(official)),
        200,
        "select public jury",
    )


def vote(client: httpx.Client, commitment_id: str, handle: str, choice: str, reason: str):
    check(
        client.post(
            f"{API}/commitments/{commitment_id}/vote",
            headers=headers(handle),
            json={"vote": choice, "reason": reason},
        ),
        201,
        f"vote {choice} as {handle}",
    )


def main() -> None:
    print(f"API: {API}")
    users = seed_users()
    resident = next(h for h in users if "resident" in h)
    official = next(h for h in users if "official" in h)
    jurors = sorted(h for h in users if "juror" in h)
    outsider = next(h for h in users if "outsider" in h)
    # Give one juror reputation to bond; an inaccurate ballot should slash it.
    with psycopg.connect(DB, autocommit=True) as conn:
        conn.execute(
            "UPDATE users SET reputation_score = 10 WHERE handle = %s",
            (jurors[2],),
        )
    print(f"Seeded {len(users)} users; resident={resident} official={official}")

    with httpx.Client(timeout=90) as client:
        for _ in range(60):
            try:
                if client.get(f"{API}/health").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        else:
            raise Failure(f"API at {API} did not become healthy")

        token = str(int(time.time()))
        created = create_civic(client, resident, official, token)
        cid = created["id"]
        check(
            client.get(f"{API}/commitments/{cid}"),
            200,
            "fetch created commitment",
        )

        join_pool(client, cid, jurors, stakes={jurors[2]: 4})

        rejected = client.post(
            f"{API}/commitments/{cid}/jury-pool", headers=headers(outsider)
        )
        if rejected.status_code != 403 or WARD not in rejected.text:
            raise Failure(
                f"outsider ward join: expected 403 with ward reason, got "
                f"{rejected.status_code}: {rejected.text[:400]}"
            )
        print("  ward rule: outsider rejected (403)")

        pool = check(
            client.get(
                f"{API}/commitments/{cid}/jury-pool", headers=headers(jurors[0])
            ),
            200,
            "pool membership",
        )
        if not (pool["user_has_joined"] and pool["eligible"] and pool["pool_size"] == 3):
            raise Failure(f"unexpected pool state: {pool}")
        print("  pool: 3 joined, signed-in membership reported")

        # Self-service ward update
        check(
            client.patch(
                f"{API}/users/me",
                headers=headers(outsider),
                json={"ward": WARD},
            ),
            200,
            "update ward",
        )
        me = check(
            client.get(f"{API}/users/me", headers=headers(outsider)),
            200,
            "read own profile",
        )
        if me["ward"] != WARD:
            raise Failure(f"ward was not saved: {me}")
        print("  profile: ward saved for the signed-in user")

        # Milestone: author creates + submits, a seated juror verifies.
        milestone_list = check(
            client.post(
                f"{API}/commitments/{cid}/milestones",
                headers=headers(resident),
                json={
                    "title": "Streetlight audit completed",
                    "detail": "Dated photos of all 40 poles.",
                },
            ),
            201,
            "create milestone",
        )
        mid = milestone_list["milestones"][0]["id"]
        check(
            client.post(
                f"{API}/commitments/{cid}/milestones/{mid}/submit",
                headers=headers(resident),
            ),
            200,
            "submit milestone",
        )

        open_voting(client, cid, official)
        detail = check(
            client.get(f"{API}/commitments/{cid}"), 200, "read opened commitment"
        )
        if detail["status"] != "in_verification" or detail["juror_count"] != 3:
            raise Failure(f"expected in_verification with 3 jurors, got {detail}")
        print("  deadline: moved to in_verification and seated 3 jurors")

        check(
            client.post(
                f"{API}/commitments/{cid}/milestones/{mid}/verify",
                headers=headers(jurors[0]),
                json={"decision": "verified"},
            ),
            200,
            "verify milestone",
        )
        progress = check(
            client.get(f"{API}/commitments/{cid}/milestones"),
            200,
            "milestone progress",
        )
        if progress["progress"] != 1.0:
            raise Failure(f"milestone progress not complete: {progress}")
        print("  milestone: juror verified, progress 100%")

        vote(client, cid, jurors[0], "met", "All poles photographed lit")
        vote(client, cid, jurors[1], "met", "Counted 40 working lights")
        vote(client, cid, jurors[2], "broken", "Two poles were still dark")

        detail = check(client.get(f"{API}/commitments/{cid}"), 200, "verdict")
        if detail["status"] != "met":
            raise Failure(f"expected MET verdict, got {detail['status']}")
        if detail["author"]["handle"] != resident:
            raise Failure(f"author provenance missing: {detail.get('author')}")
        if detail["accountable_id"] != users[official]:
            raise Failure("accountable party was not the linked official")
        votes = check(
            client.get(f"{API}/commitments/{cid}/votes"), 200, "vote list"
        )
        if len(votes) != 3 or not all(v.get("juror") for v in votes):
            raise Failure(f"vote provenance missing: {votes}")
        official_profile = check(
            client.get(f"{API}/users/{official}"), 200, "official profile"
        )
        if float(official_profile["user"]["reputation_score"]) < 5:
            raise Failure(f"reputation did not accrue to official: {official_profile}")
        if official_profile["stats"]["commitments_met"] < 1:
            raise Failure(f"official completion stats missing: {official_profile['stats']}")
        print("  verdict: MET; author + accountable official + juror identities present")
        print("  reputation: +5 credited to the official, not the resident")

        with psycopg.connect(DB) as conn:
            stake_row = conn.execute(
                """
                SELECT jp.stake_slashed, u.reputation_score
                FROM jury_pools jp JOIN users u ON u.id = jp.user_id
                WHERE jp.commitment_id = %s AND u.handle = %s
                """,
                (uuid.UUID(cid), jurors[2]),
            ).fetchone()
        if not stake_row or float(stake_row[0]) != 4:
            raise Failure(f"inaccurate juror's 4-point bond was not slashed: {stake_row}")
        if float(stake_row[1]) >= 0:
            raise Failure(f"slashed juror score did not fall: {stake_row}")
        print("  staking: inaccurate juror lost the 4-point reputation bond")

        # Saved
        check(
            client.post(f"{API}/saved/{cid}", headers=headers(official)),
            201,
            "save commitment",
        )
        saved = check(
            client.get(f"{API}/saved", headers=headers(official)), 200, "saved list"
        )
        if [c["id"] for c in saved] != [cid]:
            raise Failure(f"saved list mismatch: {saved}")
        check(
            client.delete(f"{API}/saved/{cid}", headers=headers(official)),
            200,
            "unsave commitment",
        )
        print("  saved: persisted and removed")

        # Search
        found = check(
            client.get(f"{API}/commitments?q={token}&public=true"),
            200,
            "search commitments",
        )
        if cid not in [c["id"] for c in found["commitments"]]:
            raise Failure(f"search did not find commitment: {found}")
        print("  search: public commitment found by query")

        # Report + moderator resolution
        check(
            client.post(
                f"{API}/reports",
                headers=headers(jurors[0]),
                json={"commitment_id": cid, "reason": "Check the source citation"},
            ),
            201,
            "create report",
        )
        reports = check(
            client.get(f"{API}/reports?status=pending", headers=headers(official)),
            200,
            "moderation reports",
        )
        report = next((r for r in reports if r["commitment_id"] == cid), None)
        if not report:
            raise Failure(f"report missing from moderator queue: {reports}")
        check(
            client.post(
                f"{API}/reports/{report['id']}/resolve",
                headers=headers(official),
                json={"decision": "reviewed"},
            ),
            200,
            "resolve report",
        )
        print("  moderation: report queued and resolved")

        # ── Dispute + appeal ──────────────────────────────────────────
        created2 = create_civic(client, resident, official, f"{token}-appeal")
        cid2 = created2["id"]
        join_pool(client, cid2, jurors)
        open_voting(client, cid2, official)

        vote(client, cid2, jurors[0], "met", "Counted the lights")
        vote(client, cid2, jurors[1], "broken", "Photos show dark poles")
        vote(client, cid2, jurors[2], "abstain", "Need a night visit")

        disputed = check(
            client.get(f"{API}/commitments/{cid2}"), 200, "disputed verdict"
        )
        if disputed["status"] != "disputed":
            raise Failure(f"expected DISPUTED, got {disputed['status']}")
        print("  dispute: tied ballot resolved as DISPUTED")

        appealed = check(
            client.post(
                f"{API}/commitments/{cid2}/appeal",
                headers=headers(official),
                json={
                    "reason": "The night-visit evidence was submitted after the vote opened."
                },
            ),
            200,
            "appeal verdict",
        )
        if not (
            appealed["status"] == "in_verification"
            and appealed["appeal_count"] == 1
            and appealed["appeal_reason"]
        ):
            raise Failure(f"appeal did not reopen voting: {appealed}")
        print("  appeal: reopened with a fresh window and stored reason")

        for handle in jurors:
            vote(client, cid2, handle, "met", "Re-checked the after photos")

        resolved2 = check(
            client.get(f"{API}/commitments/{cid2}"), 200, "appealed verdict"
        )
        if resolved2["status"] != "met":
            raise Failure(f"appeal re-vote expected MET, got {resolved2['status']}")
        print("  appeal: re-vote produced MET")

    print("\nE2E PASS")
    print(f"  civic commitment: {cid}")
    print(f"  appealed commitment: {cid2}")


if __name__ == "__main__":
    try:
        main()
    except Failure as exc:
        print(f"\nE2E FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:  # noqa: BLE001 - surface setup errors clearly
        print(f"\nE2E ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
