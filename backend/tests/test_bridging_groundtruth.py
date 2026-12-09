"""Ground-truth checks for civic bridging clustering.

The demo seed used to ask the evaluator to label its own data. These tests plant
known groups instead and score recovery with adjusted Rand index (ARI).
"""

from __future__ import annotations

import uuid

import pytest

from app.config import get_settings
from app.models.vote import VoteChoice
from app.services.bridging import (
    build_histories,
    build_similarity_matrix,
    cluster_jurors,
)
from tests.bridging_benchmark import (
    adjusted_rand_index,
    cluster_labels,
    generate_dataset,
    score,
)

SETTINGS = get_settings()
THRESHOLD = SETTINGS.bridging_agreement_threshold
MIN_SHARED = SETTINGS.bridging_min_shared_ballots


def test_ari_implementation_matches_known_values():
    assert adjusted_rand_index([0, 0, 1, 1], [0, 0, 1, 1]) == 1.0
    assert adjusted_rand_index([0, 0, 1, 1], [1, 1, 0, 0]) == 1.0
    assert adjusted_rand_index([0, 0, 1, 1], [0, 1, 0, 1]) == pytest.approx(-0.5)


def test_planted_groups_recover_at_ten_percent_noise():
    dataset = generate_dataset(noise=0.10, seed=7)
    ari = score(dataset, threshold=THRESHOLD, min_shared=MIN_SHARED)
    assert ari >= 0.80, f"ARI {ari:.3f} below 0.80 at {THRESHOLD=} {MIN_SHARED=}"


def test_twenty_percent_noise_is_reported_not_asserted():
    dataset = generate_dataset(noise=0.20, seed=7)
    ari = score(dataset, threshold=THRESHOLD, min_shared=MIN_SHARED)
    # No accuracy gate here: the benchmark table records the lower recovery.
    assert 0.0 <= ari <= 1.0


def test_one_group_yields_one_cluster():
    dataset = generate_dataset(noise=0.10, seed=3, groups=1)
    labels = cluster_labels(
        dataset, threshold=THRESHOLD, min_shared=MIN_SHARED
    )
    assert len(set(labels)) == 1


def test_two_identical_groups_merge_into_one_cluster():
    jurors = [uuid.uuid4() for _ in range(10)]
    history = {
        uuid.uuid4(): VoteChoice.MET,
        uuid.uuid4(): VoteChoice.BROKEN,
        uuid.uuid4(): VoteChoice.MET,
        uuid.uuid4(): VoteChoice.MET,
        uuid.uuid4(): VoteChoice.BROKEN,
    }
    histories = {juror: dict(history) for juror in jurors}
    matrix = build_similarity_matrix(histories, jurors, min_shared=MIN_SHARED)
    clusters = cluster_jurors(jurors, matrix, threshold=THRESHOLD)
    # Identical behaviour is indistinguishable, so honest clustering merges it.
    assert len(clusters) == 1
    assert sorted(len(cluster) for cluster in clusters) == [10]


def test_juror_with_no_overlap_stays_unknown():
    known = [uuid.uuid4() for _ in range(4)]
    stranger = uuid.uuid4()
    shared = {uuid.uuid4(): VoteChoice.MET for _ in range(5)}
    histories = {juror: dict(shared) for juror in known}
    histories[stranger] = {uuid.uuid4(): VoteChoice.MET}
    jurors = known + [stranger]

    matrix = build_similarity_matrix(histories, jurors, min_shared=MIN_SHARED)
    assert all(matrix[(stranger, juror)] is None for juror in known)

    clusters = cluster_jurors(jurors, matrix, threshold=THRESHOLD)
    stranger_cluster = next(c for c in clusters if stranger in c)
    assert stranger_cluster == [stranger]


def test_mixed_topics_cluster_differently_from_one_fixed_lean():
    baseline = generate_dataset(noise=0.10, seed=11, coverage=0.70)
    mixed = generate_dataset(noise=0.10, seed=11, coverage=0.70, mixed_topic=True)

    baseline_labels = cluster_labels(
        baseline, threshold=THRESHOLD, min_shared=MIN_SHARED
    )
    mixed_labels = cluster_labels(
        mixed, threshold=THRESHOLD, min_shared=MIN_SHARED
    )
    assert baseline_labels != mixed_labels

    # Groups that agree on part of the ballot can merge, so recovery is lower.
    assert score(mixed, threshold=THRESHOLD, min_shared=MIN_SHARED) < score(
        baseline, threshold=THRESHOLD, min_shared=MIN_SHARED
    )


def test_two_juror_pool_never_forces_a_merge():
    a, b = uuid.uuid4(), uuid.uuid4()
    same = {uuid.uuid4(): VoteChoice.MET for _ in range(5)}
    histories = {a: dict(same), b: dict(same)}
    matrix = build_similarity_matrix(histories, [a, b], min_shared=MIN_SHARED)
    assert len(cluster_jurors([a, b], matrix, threshold=THRESHOLD)) == 1

    opposed = {
        a: {commitment: VoteChoice.MET for commitment in same},
        b: {commitment: VoteChoice.BROKEN for commitment in same},
    }
    matrix = build_similarity_matrix(opposed, [a, b], min_shared=MIN_SHARED)
    assert len(cluster_jurors([a, b], matrix, threshold=THRESHOLD)) == 2
