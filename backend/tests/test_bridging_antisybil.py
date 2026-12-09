"""Anti-sybil rules for cross-cluster bridging."""

from __future__ import annotations

from datetime import datetime, timedelta
import uuid

from app.models.vote import VoteChoice
from app.services.bridging import (
    JurorAccount,
    evaluate_bridging,
    is_eligible,
    is_flagged_cluster_pair,
    is_stably_dissimilar,
)

NOW = datetime(2026, 12, 9, 12, 0, 0)


def _bloc(
    jurors: list[uuid.UUID], choice: VoteChoice, commitments: list[uuid.UUID]
):
    return {juror: {commitment: choice for commitment in commitments} for juror in jurors}


def _times(
    jurors: list[uuid.UUID],
    commitments: list[uuid.UUID],
    *,
    start: datetime = NOW - timedelta(days=60),
) -> dict[tuple[uuid.UUID, uuid.UUID], datetime]:
    return {
        (juror, commitment): start + timedelta(days=index * 10)
        for juror in jurors
        for index, commitment in enumerate(commitments)
    }


def _accounts(
    jurors: list[uuid.UUID],
    *,
    created: list[datetime],
    reputation: float = 50.0,
    resolved_votes: int = 10,
) -> dict[uuid.UUID, JurorAccount]:
    return {
        juror: JurorAccount(
            created_at=created[index % len(created)],
            reputation=reputation,
            resolved_votes=resolved_votes,
        )
        for index, juror in enumerate(jurors)
    }


def _scenario(*, same_week: bool):
    left = [uuid.uuid4() for _ in range(5)]
    right = [uuid.uuid4() for _ in range(5)]
    commitments = [uuid.uuid4() for _ in range(6)]
    histories = {
        **_bloc(left, VoteChoice.MET, commitments),
        **_bloc(right, VoteChoice.BROKEN, commitments),
    }
    vote_times = {
        **_times(left, commitments),
        **_times(right, commitments),
    }
    votes = [(juror, VoteChoice.MET) for juror in left + right]

    if same_week:
        created = [NOW - timedelta(days=40 + index % 3) for index in range(10)]
    else:
        # Spread the ten accounts across 90 days: no 7-day window holds >60%.
        created = [NOW - timedelta(days=200 - index * 10) for index in range(10)]

    accounts = _accounts(left + right, created=created)
    ballots = {commitment: 10 for commitment in commitments}
    return votes, histories, accounts, vote_times, ballots


def test_same_week_fake_clusters_are_flagged_not_verified():
    votes, histories, accounts, vote_times, ballots = _scenario(same_week=True)
    result = evaluate_bridging(
        votes,
        histories,
        category="civic",
        accounts=accounts,
        now=NOW,
        vote_times=vote_times,
        ballot_voter_counts=ballots,
    )
    assert result.verdict == "met"
    assert result.applied is True
    assert result.flagged is True
    assert result.reason == "flagged_cluster_overlap"
    assert result.winning_clusters == 2


def test_aged_spread_out_clusters_are_verified():
    votes, histories, accounts, vote_times, ballots = _scenario(same_week=False)
    result = evaluate_bridging(
        votes,
        histories,
        category="civic",
        accounts=accounts,
        now=NOW,
        vote_times=vote_times,
        ballot_voter_counts=ballots,
    )
    assert result.verdict == "met"
    assert result.applied is True
    assert result.flagged is False
    assert result.reason is None
    assert result.winning_clusters == 2


def test_eligibility_requires_age_reputation_and_resolved_votes():
    eligible = JurorAccount(
        created_at=NOW - timedelta(days=20),
        reputation=50,
        resolved_votes=10,
    )
    assert is_eligible(eligible, NOW)

    too_young = JurorAccount(
        created_at=NOW - timedelta(days=13),
        reputation=50,
        resolved_votes=10,
    )
    assert not is_eligible(too_young, NOW)

    low_reputation = JurorAccount(
        created_at=NOW - timedelta(days=30),
        reputation=9.99,
        resolved_votes=10,
    )
    assert not is_eligible(low_reputation, NOW)

    few_votes = JurorAccount(
        created_at=NOW - timedelta(days=30),
        reputation=50,
        resolved_votes=4,
    )
    assert not is_eligible(few_votes, NOW)


def test_ineligible_jurors_do_not_form_clusters():
    votes, histories, accounts, vote_times, ballots = _scenario(same_week=False)
    # Make every account younger than 14 days.
    young = {
        juror: JurorAccount(
            created_at=NOW - timedelta(days=5),
            reputation=account.reputation,
            resolved_votes=account.resolved_votes,
        )
        for juror, account in accounts.items()
    }
    result = evaluate_bridging(
        votes,
        histories,
        category="civic",
        accounts=young,
        now=NOW,
        vote_times=vote_times,
        ballot_voter_counts=ballots,
    )
    assert result.applied is False
    assert result.reason == "ineligible_jurors"
    assert result.flagged is False


def test_disagreement_on_low_signal_promises_is_ignored():
    a, b = uuid.uuid4(), uuid.uuid4()
    commitments = [uuid.uuid4() for _ in range(4)]
    histories = {
        a: {commitment: VoteChoice.MET for commitment in commitments},
        b: {commitment: VoteChoice.BROKEN for commitment in commitments},
    }
    vote_times = {
        **{(a, commitment): NOW - timedelta(days=20) for commitment in commitments},
        **{(b, commitment): NOW - timedelta(days=20) for commitment in commitments},
    }
    # Each promise has only 4 voters, below the 5-voter signal floor.
    assert not is_stably_dissimilar(
        a, b, histories, vote_times, {commitment: 4 for commitment in commitments}
    )


def test_separation_needs_three_disagreements_across_two_weeks():
    a, b = uuid.uuid4(), uuid.uuid4()
    commitments = [uuid.uuid4() for _ in range(4)]
    histories = {
        a: {commitment: VoteChoice.MET for commitment in commitments},
        b: {commitment: VoteChoice.BROKEN for commitment in commitments},
    }
    counts = {commitment: 10 for commitment in commitments}

    one_week = {
        **{(a, c): NOW - timedelta(days=1) for c in commitments},
        **{(b, c): NOW - timedelta(days=1) for c in commitments},
    }
    assert not is_stably_dissimilar(a, b, histories, one_week, counts)

    two_weeks = {
        **{(a, c): NOW - timedelta(days=1 if i < 3 else 20) for i, c in enumerate(commitments)},
        **{(b, c): NOW - timedelta(days=1 if i < 3 else 20) for i, c in enumerate(commitments)},
    }
    assert is_stably_dissimilar(a, b, histories, two_weeks, counts)


def test_flag_threshold_is_strictly_more_than_sixty_percent():
    left = [uuid.uuid4() for _ in range(5)]
    right = [uuid.uuid4() for _ in range(5)]
    # 6 of 10 combined, and 3 of 5 in each cluster, is exactly 60%.
    accounts = _accounts(
        left + right,
        created=[
            NOW - timedelta(days=1),
            NOW - timedelta(days=2),
            NOW - timedelta(days=3),
            NOW - timedelta(days=40),
            NOW - timedelta(days=50),
            NOW - timedelta(days=1),
            NOW - timedelta(days=2),
            NOW - timedelta(days=3),
            NOW - timedelta(days=60),
            NOW - timedelta(days=70),
        ],
    )
    assert not is_flagged_cluster_pair(left, right, accounts)


def test_each_cluster_is_checked_separately():
    fresh = [uuid.uuid4() for _ in range(5)]
    aged = [uuid.uuid4() for _ in range(10)]
    accounts = _accounts(
        fresh + aged,
        created=[NOW - timedelta(days=1 + index) for index in range(5)]
        + [NOW - timedelta(days=50 + index * 10) for index in range(10)],
    )
    # Combined is 5 of 15 (33%), but the fresh cluster alone is 100%.
    assert is_flagged_cluster_pair(fresh, aged, accounts)


def test_two_aged_accounts_do_not_hide_two_fake_clusters():
    left_fake = [uuid.uuid4() for _ in range(5)]
    right_fake = [uuid.uuid4() for _ in range(5)]
    left_aged = [uuid.uuid4() for _ in range(2)]
    right_aged = [uuid.uuid4() for _ in range(2)]
    accounts = _accounts(
        left_fake + left_aged + right_fake + right_aged,
        created=[NOW - timedelta(days=1 + index) for index in range(5)]
        + [NOW - timedelta(days=100), NOW - timedelta(days=110)]
        + [NOW - timedelta(days=1 + index) for index in range(5)]
        + [NOW - timedelta(days=120), NOW - timedelta(days=130)],
    )
    # Each cluster is 5/7 (71%) fresh, combined 10/14 (71%).
    assert is_flagged_cluster_pair(left_fake + left_aged, right_fake + right_aged, accounts)
