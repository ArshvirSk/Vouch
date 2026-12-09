"""Cluster-aware civic jury selection.

Bridging can only check cross-group agreement when a jury contains jurors
from more than one historical voting cluster. This module uses the same
similarity matrix and clustering as verdict evaluation to reserve seats in at
least two clusters when the pool has enough known voting history.
"""

from dataclasses import dataclass
import random
import uuid

from app.models.vote import VoteChoice
from app.services.bridging import (
    AGREEMENT_THRESHOLD,
    MIN_SHARED_BALLOTS,
    build_similarity_matrix,
    cluster_jurors,
)
from app.services.jury_weighting import weighted_pick_without_replacement


@dataclass(frozen=True)
class ClusterSelection:
    selected: list
    applied: bool
    cluster_count: int
    reason: str | None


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


def select_cluster_spanning_jurors(
    candidates: list,
    weights: list[float],
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]],
    k: int,
    *,
    min_shared: int = MIN_SHARED_BALLOTS,
    threshold: float = AGREEMENT_THRESHOLD,
) -> ClusterSelection:
    """Draw ``k`` candidates, reserving seats in two known clusters.

    ``candidates`` are pool entries with a ``user_id``. The function falls
    back to the ordinary weighted draw when there are fewer than two clusters
    with known voting history, or when ``k`` cannot span two seats.
    """
    if k <= 0 or not candidates:
        return ClusterSelection([], False, 0, "empty_pool")

    fallback = weighted_pick_without_replacement(candidates, weights, k)
    by_id = {candidate.user_id: candidate for candidate in candidates}
    weight_by_id = {
        candidate.user_id: max(1.0, float(weight))
        for candidate, weight in zip(candidates, weights)
    }
    juror_ids = list(by_id)
    matrix = build_similarity_matrix(histories, juror_ids, min_shared=min_shared)
    clusters = cluster_jurors(juror_ids, matrix, threshold=threshold)

    known_clusters = [
        cluster
        for cluster in clusters
        if any(_has_known_comparison(j, juror_ids, matrix) for j in cluster)
    ]
    if k < 2 or len(known_clusters) < 2:
        return ClusterSelection(fallback, False, len(known_clusters), "insufficient_clusters")

    # Pick two distinct clusters, weighted by their total member weight, so a
    # large bloc does not always decide which groups are represented.
    cluster_weights = [
        sum(weight_by_id[j] for j in cluster) for cluster in known_clusters
    ]
    first_idx, second_idx = _two_distinct(
        list(range(len(known_clusters))), cluster_weights
    )

    selected: list = []
    for cluster_idx in (first_idx, second_idx):
        cluster = known_clusters[cluster_idx]
        cluster_candidates = [by_id[j] for j in cluster]
        cluster_weights = [weight_by_id[j] for j in cluster]
        selected.extend(
            weighted_pick_without_replacement(cluster_candidates, cluster_weights, 1)
        )

    selected_ids = {candidate.user_id for candidate in selected}
    remaining = [
        candidate for candidate in candidates if candidate.user_id not in selected_ids
    ]
    remaining_weights = [weight_by_id[candidate.user_id] for candidate in remaining]
    selected.extend(
        weighted_pick_without_replacement(
            remaining, remaining_weights, k - len(selected)
        )
    )
    return ClusterSelection(selected[:k], True, len(known_clusters), None)


def _two_distinct(indices, weights: list[float]) -> tuple[int, int]:
    """Draw two different cluster indices without replacement."""
    pool = list(indices)
    first = random.choices(pool, weights=weights, k=1)[0]
    pool.remove(first)
    second = random.choices(
        pool, weights=[weights[i] for i in pool], k=1
    )[0]
    return first, second
