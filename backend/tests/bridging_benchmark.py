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


@dataclass(frozen=True)
class Dataset:
    rows: list[tuple[uuid.UUID, uuid.UUID, VoteChoice]]
    jurors: list[uuid.UUID]
    truth: dict[uuid.UUID, int]


def generate_dataset(
    *,
    noise: float,
    seed: int,
    groups: int = 3,
    group_size: int = 5,
    promises: int = PROMISES,
    coverage: tuple[float, float] = (0.50, 0.70),
) -> Dataset:
    """Plant ``groups`` blocs with hidden lean profiles and random coverage.

    Each juror votes on 50-70% of the promises. A hidden lean profile sets the
    base choice per promise, then ``noise`` flips it (met <-> broken).
    Group 0 supports every promise, group 1 supports the first third, and
    group 2 supports the middle third. The profiles disagree with each other
    on about two thirds of the promises, so the groups are separable.
    """
    rng = random.Random(seed)
    commitments = [uuid.uuid4() for _ in range(promises)]
    rows: list[tuple[uuid.UUID, uuid.UUID, VoteChoice]] = []
    jurors: list[uuid.UUID] = []
    truth: dict[uuid.UUID, int] = {}

    for group in range(groups):
        for _ in range(group_size):
            juror = uuid.uuid4()
            jurors.append(juror)
            truth[juror] = group
            rate = rng.uniform(*coverage)
            for commitment_id in commitments:
                if rng.random() > rate:
                    continue
                vote = (
                    VoteChoice.MET
                    if _lean_profile(group, commitment_id, commitments)
                    else VoteChoice.BROKEN
                )
                if rng.random() < noise:
                    vote = (
                        VoteChoice.BROKEN
                        if vote == VoteChoice.MET
                        else VoteChoice.MET
                    )
                rows.append((juror, commitment_id, vote))

    return Dataset(rows=rows, jurors=jurors, truth=truth)


def _lean_profile(
    group: int, commitment_id: uuid.UUID, commitments: list[uuid.UUID]
) -> bool:
    index = commitments.index(commitment_id)
    third = len(commitments) / 3
    if group == 0:
        return True
    if group == 1:
        return index < third
    if group == 2:
        return third <= index < 2 * third
    return index % 2 == 0


def adjusted_rand_index(
    truth: list[int], predicted: list[int]
) -> float:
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
    predicted_pairs = sum(
        choose2(count) for count in _counts(predicted).values()
    )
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


def cluster_labels(dataset: Dataset, *, threshold: float, min_shared: int) -> list[int]:
    histories = build_histories(dataset.rows)
    matrix = build_similarity_matrix(
        histories, dataset.jurors, min_shared=min_shared
    )
    clusters = cluster_jurors(dataset.jurors, matrix, threshold=threshold)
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
