"""Shared synthetic data and scoring for the bridging benchmark.

Not a test module. Both ``test_bridging_groundtruth.py`` and
``scripts/bridging_bench.py`` use these functions so the asserted defaults and
the printed table come from the same generator.
"""

from __future__ import annotations

from dataclasses import dataclass
import random
import uuid

from app.models.vote import VoteChoice
from app.services.bridging import (
    build_histories,
    build_similarity_matrix,
    cluster_jurors,
)

PROMISES = 30
SWING_GROUP = -1


@dataclass(frozen=True)
class Dataset:
    rows: list[tuple[uuid.UUID, uuid.UUID, VoteChoice]]
    jurors: list[uuid.UUID]
    truth: dict[uuid.UUID, int]
    swing_jurors: frozenset[uuid.UUID] = frozenset()


def generate_dataset(
    *,
    noise: float,
    seed: int,
    groups: int = 3,
    group_size: int = 5,
    promises: int = PROMISES,
    coverage: float | tuple[float, float] = (0.50, 0.70),
    swing_ratio: float = 0.0,
    mixed_topic: bool = False,
) -> Dataset:
    """Plant blocs with hidden lean profiles and random ballot coverage.

    ``coverage`` is either one rate for every juror or a uniform range. A
    hidden lean profile sets the base choice per promise, then ``noise`` flips
    it (met <-> broken). Group 0 supports every promise, group 1 supports the
    first third, group 2 the middle third, and group 3 alternates.

    ``swing_ratio`` replaces that fraction of jurors with independents who
    vote 50/50. They get truth label -1 and should stay out of blocs.

    ``mixed_topic`` makes groups overlap on some topics and split on others:
    the first third is consensus, the middle third separates even groups from
    odd groups, and the last third splits promise by promise. Groups therefore
    share positions on part of the ballot, unlike the baseline lean profiles.
    """
    rng = random.Random(seed)
    commitments = [uuid.uuid4() for _ in range(promises)]
    rows: list[tuple[uuid.UUID, uuid.UUID, VoteChoice]] = []
    jurors: list[uuid.UUID] = []
    truth: dict[uuid.UUID, int] = {}
    swing: set[uuid.UUID] = set()
    total_jurors = groups * group_size
    swing_count = round(total_jurors * swing_ratio)

    for group in range(groups):
        for _ in range(group_size):
            juror = uuid.uuid4()
            jurors.append(juror)
            truth[juror] = group
            rate = (
                coverage
                if isinstance(coverage, (int, float))
                else rng.uniform(*coverage)
            )
            for commitment_id in commitments:
                if rng.random() > rate:
                    continue
                vote = (
                    VoteChoice.MET
                    if _lean_profile(group, commitment_id, commitments, mixed_topic)
                    else VoteChoice.BROKEN
                )
                if rng.random() < noise:
                    vote = (
                        VoteChoice.BROKEN
                        if vote == VoteChoice.MET
                        else VoteChoice.MET
                    )
                rows.append((juror, commitment_id, vote))

    for index in range(swing_count):
        juror = uuid.uuid4()
        jurors.append(juror)
        truth[juror] = SWING_GROUP
        swing.add(juror)
        rate = (
            coverage
            if isinstance(coverage, (int, float))
            else rng.uniform(*coverage)
        )
        for commitment_id in commitments:
            if rng.random() > rate:
                continue
            vote = VoteChoice.MET if rng.random() < 0.5 else VoteChoice.BROKEN
            rows.append((juror, commitment_id, vote))

    return Dataset(
        rows=rows,
        jurors=jurors,
        truth=truth,
        swing_jurors=frozenset(swing),
    )


def _lean_profile(
    group: int,
    commitment_id: uuid.UUID,
    commitments: list[uuid.UUID],
    mixed_topic: bool = False,
) -> bool:
    index = commitments.index(commitment_id)
    third = len(commitments) / 3
    if group == 0:
        base = True
    elif group == 1:
        base = index < third
    elif group == 2:
        base = third <= index < 2 * third
    else:
        base = index % 2 == 0
    if mixed_topic:
        # Consensus on the first third, partial overlap on the middle third,
        # and group-specific splits on the last third.
        if index < third:
            return True
        if index < 2 * third:
            return group % 2 == 0
        return (index + group) % 2 == 0
    return base


def adjusted_rand_index(truth: list[int], predicted: list[int]) -> float:
    """Adjusted Rand index, implemented without scikit-learn.

    ``1.0`` is a perfect match, ``0.0`` is chance-level agreement.
    """
    if len(truth) != len(predicted):
        raise ValueError("truth and predicted must have the same length")
    n = len(truth)
    if n < 2:
        return 1.0

    def choose2(x: int) -> float:
        return x * (x - 1) / 2.0

    table: dict[tuple[int, int], int] = {}
    for t, p in zip(truth, predicted):
        table[(t, p)] = table.get((t, p), 0) + 1
    pairs = sum(choose2(count) for count in table.values())
    truth_pairs = sum(choose2(count) for count in _counts(truth).values())
    predicted_pairs = sum(choose2(count) for count in _counts(predicted).values())
    total_pairs = choose2(n)
    expected = truth_pairs * predicted_pairs / total_pairs
    maximum = (truth_pairs + predicted_pairs) / 2.0
    if maximum == expected:
        return 1.0
    return (pairs - expected) / (maximum - expected)


def _counts(labels: list[int]) -> dict[int, int]:
    counts: dict[int, int] = {}
    for label in labels:
        counts[label] = counts.get(label, 0) + 1
    return counts


def clusters_for(
    dataset: Dataset, *, threshold: float, min_shared: int
) -> list[list[uuid.UUID]]:
    histories = build_histories(dataset.rows)
    matrix = build_similarity_matrix(
        histories, dataset.jurors, min_shared=min_shared
    )
    return cluster_jurors(dataset.jurors, matrix, threshold=threshold)


def cluster_labels(
    dataset: Dataset, *, threshold: float, min_shared: int
) -> list[int]:
    clusters = clusters_for(dataset, threshold=threshold, min_shared=min_shared)
    label_by_juror = {
        juror: index
        for index, cluster in enumerate(clusters)
        for juror in cluster
    }
    return [label_by_juror[juror] for juror in dataset.jurors]


def score(dataset: Dataset, *, threshold: float, min_shared: int) -> float:
    predicted = cluster_labels(
        dataset, threshold=threshold, min_shared=min_shared
    )
    truth = [dataset.truth[juror] for juror in dataset.jurors]
    return adjusted_rand_index(truth, predicted)


def _cluster_context(dataset: Dataset, *, threshold: float, min_shared: int):
    from app.services.bridging import cluster_cohesion

    histories = build_histories(dataset.rows)
    matrix = build_similarity_matrix(
        histories, dataset.jurors, min_shared=min_shared
    )
    clusters = cluster_jurors(dataset.jurors, matrix, threshold=threshold)
    votes = {juror: vote for juror, _commitment, vote in dataset.rows}
    met = sum(1 for vote in votes.values() if vote == VoteChoice.MET)
    broken = sum(1 for vote in votes.values() if vote == VoteChoice.BROKEN)
    majority = "met" if met > broken else "broken" if broken > met else None
    return matrix, clusters, votes, majority, cluster_cohesion


def genuine_support(
    dataset: Dataset,
    *,
    threshold: float,
    min_shared: int,
    floor: float,
    min_size: int = 3,
) -> tuple[int, int]:
    """Pure-group clusters that back the majority, before and after gating.

    A cluster is pure when every member has the same planted truth label and
    none is a swing juror. These are the blocs the gate must keep.
    """
    matrix, clusters, votes, majority, cohesion_of = _cluster_context(
        dataset, threshold=threshold, min_shared=min_shared
    )
    if majority is None:
        return 0, 0
    before = after = 0
    for cluster in clusters:
        if len(cluster) < 2:
            continue
        labels = {dataset.truth.get(juror) for juror in cluster}
        if len(labels) != 1 or SWING_GROUP in labels:
            continue
        met = sum(1 for j in cluster if votes.get(j) == VoteChoice.MET)
        broken = sum(1 for j in cluster if votes.get(j) == VoteChoice.BROKEN)
        choice = "met" if met > broken else "broken" if broken > met else None
        if choice != majority:
            continue
        before += 1
        if len(cluster) >= min_size and cohesion_of(cluster, matrix) >= floor:
            after += 1
    return before, after


def swing_only_support(
    dataset: Dataset,
    *,
    threshold: float,
    min_shared: int,
    floor: float,
    min_size: int = 3,
) -> tuple[bool, bool, int]:
    """Whether a swing-only cluster would count as verdict support.

    Returns ``(before, after, swing_clusters)``. ``before`` is true when a
    cluster made only of swing jurors has at least two members and backs the
    majority. ``after`` also requires the size and cohesion gate. A cluster of
    random 50/50 voters has low internal agreement, so the gate should reject
    it.
    """
    from app.services.bridging import cluster_cohesion

    histories = build_histories(dataset.rows)
    matrix = build_similarity_matrix(
        histories, dataset.jurors, min_shared=min_shared
    )
    clusters = cluster_jurors(dataset.jurors, matrix, threshold=threshold)

    votes = {
        juror: vote for juror, _commitment, vote in dataset.rows
    }
    met = sum(1 for vote in votes.values() if vote == VoteChoice.MET)
    broken = sum(1 for vote in votes.values() if vote == VoteChoice.BROKEN)
    majority = "met" if met > broken else "broken" if broken > met else None
    if majority is None:
        return False, False, 0

    before = after = False
    swing_clusters = 0
    for cluster in clusters:
        if len(cluster) < 2:
            continue
        if not all(juror in dataset.swing_jurors for juror in cluster):
            continue
        swing_clusters += 1
        cluster_met = sum(
            1 for juror in cluster if votes.get(juror) == VoteChoice.MET
        )
        cluster_broken = sum(
            1 for juror in cluster if votes.get(juror) == VoteChoice.BROKEN
        )
        choice = (
            "met"
            if cluster_met > cluster_broken
            else "broken"
            if cluster_broken > cluster_met
            else None
        )
        if choice != majority:
            continue
        before = True
        if (
            len(cluster) >= min_size
            and cluster_cohesion(cluster, matrix) >= floor
        ):
            after = True
    return before, after, swing_clusters


def metrics(
    dataset: Dataset, *, threshold: float, min_shared: int
) -> tuple[float, float, float]:
    """Return (ARI, swing-in-cluster rate, unclustered-juror rate)."""
    clusters = clusters_for(dataset, threshold=threshold, min_shared=min_shared)
    label_by_juror = {
        juror: index
        for index, cluster in enumerate(clusters)
        for juror in cluster
    }
    sizes = {index: len(cluster) for index, cluster in enumerate(clusters)}
    truth = [dataset.truth[juror] for juror in dataset.jurors]
    predicted = [label_by_juror[juror] for juror in dataset.jurors]
    ari = adjusted_rand_index(truth, predicted)
    if dataset.swing_jurors:
        swing_in_cluster = sum(
            1
            for juror in dataset.swing_jurors
            if sizes[label_by_juror[juror]] > 1
        ) / len(dataset.swing_jurors)
    else:
        swing_in_cluster = 0.0
    singleton_jurors = sum(
        1 for cluster in clusters if len(cluster) == 1 for _ in cluster
    )
    unclustered = singleton_jurors / len(dataset.jurors)
    return ari, swing_in_cluster, unclustered
