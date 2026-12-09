"""Cluster-aware civic jury selection tests."""

import uuid
from types import SimpleNamespace

from app.models.vote import VoteChoice
from app.services.jury_selection import select_cluster_spanning_jurors

A, B, C, D = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
C1, C2, C3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def _candidates(*ids):
    return [SimpleNamespace(user_id=j) for j in ids]


def _two_cluster_histories():
    return {
        A: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET},
        B: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET},
        C: {C1: VoteChoice.BROKEN, C2: VoteChoice.BROKEN, C3: VoteChoice.BROKEN},
        D: {C1: VoteChoice.BROKEN, C2: VoteChoice.BROKEN, C3: VoteChoice.BROKEN},
    }


def test_selection_spans_two_clusters_when_history_exists():
    candidates = _candidates(A, B, C, D)
    result = select_cluster_spanning_jurors(
        candidates, [1.0, 1.0, 1.0, 1.0], _two_cluster_histories(), 2
    )
    picked = {candidate.user_id for candidate in result.selected}
    assert result.applied is True
    assert result.cluster_count == 2
    assert len(result.selected) == 2
    assert picked & {A, B}
    assert picked & {C, D}


def test_selection_falls_back_without_history():
    candidates = _candidates(A, B, C, D)
    result = select_cluster_spanning_jurors(
        candidates, [1.0, 1.0, 1.0, 1.0], {}, 3
    )
    assert result.applied is False
    assert result.reason == "insufficient_clusters"
    assert len(result.selected) == 3
    assert len({candidate.user_id for candidate in result.selected}) == 3


def test_selection_falls_back_with_one_known_cluster():
    histories = {
        A: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET},
        B: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET},
    }
    candidates = _candidates(A, B, C, D)
    result = select_cluster_spanning_jurors(
        candidates, [1.0, 1.0, 1.0, 1.0], histories, 3
    )
    assert result.applied is False
    assert result.cluster_count == 1
    assert len(result.selected) == 3
