"""Demo ward seed shape and bridging outcome tests."""

import uuid

from app.models.vote import VoteChoice
from app.services.bridging import build_histories, evaluate_bridging
from scripts.seed_demo_ward import CLUSTERS, PLANS, demo_users

IDS = {
    (cluster, index): uuid.uuid4()
    for cluster in CLUSTERS
    for index in range(5)
}
COMMITMENT_IDS = [uuid.uuid4() for _ in PLANS]


def _choices(plan, cluster):
    choice = plan["votes"][cluster]
    if choice != "split":
        return [choice] * 5
    return ["met", "broken", "met", "broken", "abstain"]


def _all_votes():
    rows = []
    for plan, commitment_id in zip(PLANS, COMMITMENT_IDS):
        for cluster in CLUSTERS:
            for index, choice in enumerate(_choices(plan, cluster)):
                rows.append((IDS[(cluster, index)], commitment_id, VoteChoice(choice)))
    return rows


def test_demo_seed_has_three_clusters_and_ten_civic_commitments():
    users = demo_users()
    assert len(users) == 15
    assert {user["cluster"] for user in users} == set(CLUSTERS)
    assert len(PLANS) == 10
    assert all(user["ward"] == "Demo Ward 12" for user in users)


def test_demo_votes_produce_verified_broken_and_disputed_rows():
    rows = _all_votes()
    outcomes = []
    for commitment_id in COMMITMENT_IDS:
        current = [
            (juror_id, vote)
            for juror_id, cid, vote in rows
            if cid == commitment_id
        ]
        history = build_histories([row for row in rows if row[1] != commitment_id])
        outcomes.append(evaluate_bridging(current, history, category="civic"))

    assert [o.verdict for o in outcomes[:4]] == ["met"] * 4
    assert [o.verdict for o in outcomes[4:7]] == ["broken"] * 3
    assert outcomes[7].verdict == "disputed"
    assert outcomes[7].applied is True
    assert outcomes[7].cluster_count == 3
    assert outcomes[8].verdict == "disputed"
    assert outcomes[9].verdict == "disputed"
    assert outcomes[9].applied is False
