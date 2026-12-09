"""Cross-cluster bridging for civic jury verdicts.

A plain majority can be captured by one like-minded bloc. This module builds
a pairwise voting-similarity matrix from past resolved ballots, groups jurors
with agglomerative average-linkage clustering, and checks whether a majority
is supported by at least two clusters.

Cold start is explicit: if every voting juror does not have at least one
known comparison (``min_shared`` ballots), bridging is not applied and the
caller falls back to the ordinary majority rule.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from itertools import combinations
import uuid

from app.config import get_settings
from app.models.vote import VoteChoice

_SETTINGS = get_settings()
# Defaults are benchmarked by backend/scripts/bridging_bench.py.
MIN_SHARED_BALLOTS = _SETTINGS.bridging_min_shared_ballots
AGREEMENT_THRESHOLD = _SETTINGS.bridging_agreement_threshold
MIN_CIVIC_JURORS = 3
MIN_ACCOUNT_AGE_DAYS = _SETTINGS.bridging_min_account_age_days
MIN_REPUTATION = _SETTINGS.bridging_min_reputation
MIN_RESOLVED_VOTES = _SETTINGS.bridging_min_resolved_votes
LOW_SIGNAL_MIN_VOTERS = _SETTINGS.bridging_low_signal_min_voters
MIN_DISAGREEMENTS = _SETTINGS.bridging_min_disagreements
DISAGREEMENT_MIN_WEEKS = _SETTINGS.bridging_disagreement_min_weeks
FLAG_WINDOW_DAYS = _SETTINGS.bridging_flag_window_days
FLAG_SAME_WINDOW_RATIO = _SETTINGS.bridging_flag_same_window_ratio
MIN_CLUSTER_SIZE = _SETTINGS.bridging_min_cluster_size
CLUSTER_COHESION_FLOOR = _SETTINGS.bridging_cluster_cohesion_floor


@dataclass(frozen=True)
class JurorAccount:
    """Account facts used by the anti-sybil guards."""

    created_at: datetime
    reputation: float
    resolved_votes: int
    excluded: bool = False


@dataclass(frozen=True)
class BridgingOutcome:
    """Result of one civic bridging evaluation.

    ``clusters`` is JSON-ready and stores the per-cluster vote split so a
    disputed verdict can explain itself without exposing individual ballots.
    """

    applied: bool
    verdict: str
    reason: str | None
    cluster_count: int
    winning_clusters: int
    clusters: list[dict]
    flagged: bool = False


def build_histories(
    rows: list[tuple[uuid.UUID, uuid.UUID, VoteChoice]],
) -> dict[uuid.UUID, dict[uuid.UUID, VoteChoice]]:
    """Group (juror, commitment, vote) rows by juror."""
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]] = {}
    for juror_id, commitment_id, vote in rows:
        histories.setdefault(juror_id, {})[commitment_id] = vote
    return histories


def _naive(value: datetime) -> datetime:
    return value.replace(tzinfo=None) if value.tzinfo else value


def is_eligible(
    account: JurorAccount,
    now: datetime,
    *,
    min_age_days: int = MIN_ACCOUNT_AGE_DAYS,
    min_reputation: float = MIN_REPUTATION,
    min_resolved_votes: int = MIN_RESOLVED_VOTES,
) -> bool:
    """A juror counts toward cluster verification only when all floors pass."""
    age_days = (_naive(now) - _naive(account.created_at)).days
    if account.excluded:
        return False
    return (
        age_days >= min_age_days
        and account.reputation >= min_reputation
        and account.resolved_votes >= min_resolved_votes
    )


def eligible_jurors(
    jurors: list[uuid.UUID],
    accounts: dict[uuid.UUID, JurorAccount],
    now: datetime,
    **kwargs,
) -> list[uuid.UUID]:
    """Filter a juror list to accounts that pass every eligibility floor."""
    return [
        juror
        for juror in dict.fromkeys(jurors)
        if juror in accounts and is_eligible(accounts[juror], now, **kwargs)
    ]


def is_stably_dissimilar(
    a: uuid.UUID,
    b: uuid.UUID,
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]],
    vote_times: dict[tuple[uuid.UUID, uuid.UUID], datetime] | None,
    ballot_voter_counts: dict[uuid.UUID, int] | None = None,
    *,
    min_disagreements: int = MIN_DISAGREEMENTS,
    min_weeks: int = DISAGREEMENT_MIN_WEEKS,
) -> bool:
    """Only spread-out disagreement is evidence that two jurors are distinct.

    Cheap promises (fewer than the configured number of voters) cannot create
    separation. The pair needs at least ``min_disagreements`` such promises
    across at least ``min_weeks`` distinct ISO weeks.
    """
    if not vote_times:
        return False
    a_hist = histories.get(a, {})
    b_hist = histories.get(b, {})
    disagreements: list[datetime] = []
    for commitment_id in set(a_hist) & set(b_hist):
        a_vote, b_vote = a_hist[commitment_id], b_hist[commitment_id]
        if a_vote == b_vote or VoteChoice.ABSTAIN in (a_vote, b_vote):
            continue
        if (
            ballot_voter_counts is not None
            and ballot_voter_counts.get(commitment_id, 0) < LOW_SIGNAL_MIN_VOTERS
        ):
            continue
        a_time = vote_times.get((a, commitment_id))
        b_time = vote_times.get((b, commitment_id))
        if a_time is not None and b_time is not None:
            disagreements.append(max(_naive(a_time), _naive(b_time)))
    if len(disagreements) < min_disagreements:
        return False
    weeks = {
        moment.isocalendar()[:2] for moment in disagreements
    }
    return len(weeks) >= min_weeks


def _same_window_ratio(
    jurors: list[uuid.UUID],
    accounts: dict[uuid.UUID, JurorAccount],
    *,
    window_days: int,
) -> float:
    created = [
        _naive(accounts[juror].created_at)
        for juror in jurors
        if juror in accounts
    ]
    if not created:
        return 0.0
    created.sort()
    span = timedelta(days=window_days - 1)
    largest = max(
        sum(1 for other in created if start <= other <= start + span)
        for start in created
    )
    return largest / len(created)


def is_flagged_cluster_pair(
    left: list[uuid.UUID],
    right: list[uuid.UUID],
    accounts: dict[uuid.UUID, JurorAccount],
    *,
    window_days: int = FLAG_WINDOW_DAYS,
    ratio: float = FLAG_SAME_WINDOW_RATIO,
) -> bool:
    """Flag the pair, or either cluster, when members share a creation window.

    Checking each cluster separately stops a few aged accounts from diluting a
    mostly fresh bloc below the combined-pair ratio.
    """
    for cluster in (left, right, left + right):
        if _same_window_ratio(
            cluster, accounts, window_days=window_days
        ) > ratio:
            return True
    return False


def build_similarity_matrix(
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]],
    jurors: list[uuid.UUID],
    *,
    min_shared: int = MIN_SHARED_BALLOTS,
    ballot_voter_counts: dict[uuid.UUID, int] | None = None,
) -> dict[tuple[uuid.UUID, uuid.UUID], float | None]:
    """Pairwise agreement rate on commitments both jurors voted on.

    Abstains are ignored because they are not a substantive position. A pair
    with fewer than ``min_shared`` shared ballots is ``None`` (unknown).
    """
    unique = list(dict.fromkeys(jurors))
    matrix: dict[tuple[uuid.UUID, uuid.UUID], float | None] = {}
    for a, b in combinations(unique, 2):
        a_hist = histories.get(a, {})
        b_hist = histories.get(b, {})
        shared = [
            commitment_id
            for commitment_id in set(a_hist) & set(b_hist)
            if a_hist[commitment_id] != VoteChoice.ABSTAIN
            and b_hist[commitment_id] != VoteChoice.ABSTAIN
            and (
                ballot_voter_counts is None
                or ballot_voter_counts.get(commitment_id, 0)
                >= LOW_SIGNAL_MIN_VOTERS
            )
        ]
        score = None
        if len(shared) >= min_shared:
            agree = sum(1 for c in shared if a_hist[c] == b_hist[c])
            score = agree / len(shared)
        matrix[(a, b)] = score
        matrix[(b, a)] = score
    return matrix


def _average_linkage(
    left: list[uuid.UUID],
    right: list[uuid.UUID],
    matrix: dict[tuple[uuid.UUID, uuid.UUID], float | None],
) -> float | None:
    scores = [
        matrix.get((a, b))
        for a in left
        for b in right
        if matrix.get((a, b)) is not None
    ]
    if not scores:
        return None
    return sum(scores) / len(scores)  # type: ignore[arg-type]


def cluster_jurors(
    jurors: list[uuid.UUID],
    matrix: dict[tuple[uuid.UUID, uuid.UUID], float | None],
    *,
    threshold: float = AGREEMENT_THRESHOLD,
) -> list[list[uuid.UUID]]:
    """Agglomerative average-linkage clustering with a similarity floor.

    Two clusters merge only when their average known similarity is at least
    ``threshold``. Unknown pairs never force a merge.
    """
    clusters: list[list[uuid.UUID]] = [[j] for j in dict.fromkeys(jurors)]

    while len(clusters) > 1:
        best: tuple[float, int, int] | None = None
        for i in range(len(clusters)):
            for j in range(i + 1, len(clusters)):
                score = _average_linkage(clusters[i], clusters[j], matrix)
                if score is None or score < threshold:
                    continue
                if best is None or score > best[0]:
                    best = (score, i, j)

        if best is None:
            break

        _, i, j = best
        clusters[i] = clusters[i] + clusters[j]
        del clusters[j]

    return clusters


def _majority(votes: list[tuple[uuid.UUID, VoteChoice]]) -> str | None:
    met = sum(1 for _, vote in votes if vote == VoteChoice.MET)
    broken = sum(1 for _, vote in votes if vote == VoteChoice.BROKEN)
    if met > broken:
        return VoteChoice.MET.value
    if broken > met:
        return VoteChoice.BROKEN.value
    return None


def _has_known_comparison(
    juror: uuid.UUID,
    jurors: list[uuid.UUID],
    matrix: dict[tuple[uuid.UUID, uuid.UUID], float | None],
) -> bool:
    return any(
        matrix.get((juror, other)) is not None
        for other in jurors
        if other != juror
    )


def cluster_cohesion(
    cluster: list[uuid.UUID],
    matrix: dict[tuple[uuid.UUID, uuid.UUID], float | None],
) -> float:
    """Mean known pairwise agreement inside one cluster (0.0 if no pairs)."""
    scores = [
        matrix[(a, b)]
        for a, b in combinations(cluster, 2)
        if matrix.get((a, b)) is not None
    ]
    if not scores:
        return 0.0
    return sum(scores) / len(scores)  # type: ignore[arg-type]


def _merge_unstable_clusters(
    clusters: list[list[uuid.UUID]],
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]],
    vote_times: dict[tuple[uuid.UUID, uuid.UUID], datetime],
    ballot_voter_counts: dict[uuid.UUID, int] | None,
) -> list[list[uuid.UUID]]:
    """Merge clusters that lack spread-out disagreement evidence.

    A short or cheap disagreement cannot prove two blocs are independent, so
    those clusters count as one for cross-cluster support.
    """
    merged = [list(cluster) for cluster in clusters]
    changed = True
    while changed and len(merged) > 1:
        changed = False
        for i in range(len(merged)):
            for j in range(i + 1, len(merged)):
                separated = any(
                    is_stably_dissimilar(
                        a, b, histories, vote_times, ballot_voter_counts
                    )
                    for a in merged[i]
                    for b in merged[j]
                )
                if not separated:
                    merged[i] = merged[i] + merged[j]
                    del merged[j]
                    changed = True
                    break
            if changed:
                break
    return merged


def evaluate_bridging(
    votes: list[tuple[uuid.UUID, VoteChoice]],
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]],
    *,
    category: str,
    min_shared: int = MIN_SHARED_BALLOTS,
    threshold: float = AGREEMENT_THRESHOLD,
    accounts: dict[uuid.UUID, JurorAccount] | None = None,
    now: datetime | None = None,
    vote_times: dict[tuple[uuid.UUID, uuid.UUID], datetime] | None = None,
    ballot_voter_counts: dict[uuid.UUID, int] | None = None,
) -> BridgingOutcome:
    """Return the bridged verdict for a set of final ballots.

    Non-civic commitments always use the ordinary majority and report
    ``applied=False``. Civic commitments report a disputed verdict when the
    winning choice is not supported by at least two clusters, or when cluster
    data is insufficient (cold start fallback).
    """
    majority = _majority(votes)
    if majority is None:
        return BridgingOutcome(
            applied=False,
            verdict="disputed",
            reason="no_majority",
            cluster_count=0,
            winning_clusters=0,
            clusters=[],
        )

    if category != "civic":
        return BridgingOutcome(
            applied=False,
            verdict=majority,
            reason="not_civic",
            cluster_count=0,
            winning_clusters=0,
            clusters=[],
        )

    substantive = [
        (juror, vote)
        for juror, vote in votes
        if vote != VoteChoice.ABSTAIN
    ]
    voters = list(dict.fromkeys(juror for juror, _ in substantive))
    if accounts is not None:
        voters = eligible_jurors(
            voters, accounts, now or datetime.now(timezone.utc)
        )
        if len(voters) < MIN_CIVIC_JURORS:
            return BridgingOutcome(
                applied=False,
                verdict=majority,
                reason="ineligible_jurors",
                cluster_count=0,
                winning_clusters=0,
                clusters=[],
            )

    matrix = build_similarity_matrix(
        histories,
        voters,
        min_shared=min_shared,
        ballot_voter_counts=ballot_voter_counts,
    )

    cold_start = (
        len(voters) < MIN_CIVIC_JURORS
        or any(not _has_known_comparison(j, voters, matrix) for j in voters)
    )
    if cold_start:
        return BridgingOutcome(
            applied=False,
            verdict=majority,
            reason="insufficient_history",
            cluster_count=0,
            winning_clusters=0,
            clusters=[],
        )

    clusters = cluster_jurors(voters, matrix, threshold=threshold)
    if vote_times:
        clusters = _merge_unstable_clusters(
            clusters, histories, vote_times, ballot_voter_counts
        )
    vote_by_juror = dict(substantive)
    breakdown: list[dict] = []
    supporting = 0
    supporting_indices: list[int] = []
    for index, cluster in enumerate(clusters):
        met = sum(1 for j in cluster if vote_by_juror.get(j) == VoteChoice.MET)
        broken = sum(1 for j in cluster if vote_by_juror.get(j) == VoteChoice.BROKEN)
        abstain = len(cluster) - met - broken
        cluster_choice = "met" if met > broken else "broken" if broken > met else "split"
        cohesion = cluster_cohesion(cluster, matrix)
        supportable = (
            len(cluster) >= MIN_CLUSTER_SIZE
            and cohesion >= CLUSTER_COHESION_FLOOR
        )
        if supportable and cluster_choice == majority:
            supporting += 1
            supporting_indices.append(index)
        breakdown.append(
            {
                "cluster_id": index,
                "juror_ids": [str(j) for j in cluster],
                "size": len(cluster),
                "met": met,
                "broken": broken,
                "abstain": abstain,
                "choice": cluster_choice,
                "cohesion": round(cohesion, 4),
                "supportable": supportable,
            }
        )

    if supporting >= 2:
        flagged = accounts is not None and any(
            is_flagged_cluster_pair(
                clusters[i], clusters[j], accounts
            )
            for i, j in combinations(supporting_indices, 2)
        )
        return BridgingOutcome(
            applied=True,
            verdict=majority,
            reason="flagged_cluster_overlap" if flagged else None,
            cluster_count=len(clusters),
            winning_clusters=supporting,
            clusters=breakdown,
            flagged=flagged,
        )

    return BridgingOutcome(
        applied=True,
        verdict="disputed",
        reason="no_cross_cluster_agreement",
        cluster_count=len(clusters),
        winning_clusters=supporting,
        clusters=breakdown,
    )


def count_winning_clusters(
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]],
    winners: list[uuid.UUID],
    *,
    min_shared: int = MIN_SHARED_BALLOTS,
    agreement_threshold: float = AGREEMENT_THRESHOLD,
) -> int:
    """Legacy compatibility helper: count clusters among winning jurors."""
    unique_winners = list(dict.fromkeys(winners))
    if not unique_winners:
        return 0
    matrix = build_similarity_matrix(histories, unique_winners, min_shared=min_shared)
    return len(cluster_jurors(unique_winners, matrix, threshold=agreement_threshold))
