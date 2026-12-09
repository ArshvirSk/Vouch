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
from itertools import combinations
import uuid

from app.config import get_settings
from app.models.vote import VoteChoice

_SETTINGS = get_settings()
# Defaults are benchmarked by backend/scripts/bridging_bench.py.
MIN_SHARED_BALLOTS = _SETTINGS.bridging_min_shared_ballots
AGREEMENT_THRESHOLD = _SETTINGS.bridging_agreement_threshold
MIN_CIVIC_JURORS = 3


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


def build_histories(
    rows: list[tuple[uuid.UUID, uuid.UUID, VoteChoice]],
) -> dict[uuid.UUID, dict[uuid.UUID, VoteChoice]]:
    """Group (juror, commitment, vote) rows by juror."""
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]] = {}
    for juror_id, commitment_id, vote in rows:
        histories.setdefault(juror_id, {})[commitment_id] = vote
    return histories


def build_similarity_matrix(
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]],
    jurors: list[uuid.UUID],
    *,
    min_shared: int = MIN_SHARED_BALLOTS,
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


def evaluate_bridging(
    votes: list[tuple[uuid.UUID, VoteChoice]],
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]],
    *,
    category: str,
    min_shared: int = MIN_SHARED_BALLOTS,
    threshold: float = AGREEMENT_THRESHOLD,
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
    matrix = build_similarity_matrix(histories, voters, min_shared=min_shared)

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
    vote_by_juror = dict(substantive)
    breakdown: list[dict] = []
    supporting = 0
    for index, cluster in enumerate(clusters):
        met = sum(1 for j in cluster if vote_by_juror.get(j) == VoteChoice.MET)
        broken = sum(1 for j in cluster if vote_by_juror.get(j) == VoteChoice.BROKEN)
        abstain = len(cluster) - met - broken
        cluster_choice = "met" if met > broken else "broken" if broken > met else "split"
        if cluster_choice == majority:
            supporting += 1
        breakdown.append(
            {
                "cluster_id": index,
                "juror_ids": [str(j) for j in cluster],
                "size": len(cluster),
                "met": met,
                "broken": broken,
                "abstain": abstain,
                "choice": cluster_choice,
            }
        )

    if supporting >= 2:
        return BridgingOutcome(
            applied=True,
            verdict=majority,
            reason=None,
            cluster_count=len(clusters),
            winning_clusters=supporting,
            clusters=breakdown,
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
