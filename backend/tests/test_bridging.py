import uuid

from app.models.vote import VoteChoice
from app.services.bridging import (
    build_histories,
    count_winning_clusters,
    evaluate_bridging,
)

A = uuid.uuid4()
B = uuid.uuid4()
C = uuid.uuid4()
D = uuid.uuid4()
C1, C2, C3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def test_fresh_jurors_are_independent_clusters():
    assert count_winning_clusters({}, [A, B]) == 2


def test_known_bloc_with_identical_history_collapses_to_one_cluster():
    histories = {
        A: {C1: VoteChoice.MET, C2: VoteChoice.BROKEN, C3: VoteChoice.MET},
        B: {C1: VoteChoice.MET, C2: VoteChoice.BROKEN, C3: VoteChoice.MET},
    }
    assert count_winning_clusters(histories, [A, B]) == 1


def test_disagreeing_history_keeps_clusters_separate():
    histories = {
        A: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET},
        B: {C1: VoteChoice.BROKEN, C2: VoteChoice.BROKEN, C3: VoteChoice.BROKEN},
    }
    assert count_winning_clusters(histories, [A, B]) == 2


def test_min_shared_ballots_prevents_a_single_coincidence_from_linking():
    histories = {
        A: {C1: VoteChoice.MET},
        B: {C1: VoteChoice.MET},
    }
    assert count_winning_clusters(histories, [A, B]) == 2


def test_three_winners_can_have_two_clusters():
    histories = {
        A: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET},
        B: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET},
        C: {C1: VoteChoice.BROKEN, C2: VoteChoice.BROKEN, C3: VoteChoice.BROKEN},
    }
    assert count_winning_clusters(histories, [A, B, C]) == 2


def test_build_histories_groups_rows_by_juror():
    rows = [
        (A, C1, VoteChoice.MET),
        (A, C2, VoteChoice.BROKEN),
        (B, C1, VoteChoice.MET),
    ]
    histories = build_histories(rows)
    assert histories[A] == {C1: VoteChoice.MET, C2: VoteChoice.BROKEN}
    assert histories[B] == {C1: VoteChoice.MET}


# ── Bridged verdict rules ─────────────────────────────────────────

def _same_history(jurors):
    return {
        j: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET}
        for j in jurors
    }


def test_unanimous_single_cluster_vote_is_disputed():
    votes = [(A, VoteChoice.MET), (B, VoteChoice.MET), (C, VoteChoice.MET), (D, VoteChoice.MET)]
    result = evaluate_bridging(votes, _same_history([A, B, C, D]), category="civic")
    assert result.applied is True
    assert result.verdict == "disputed"
    assert result.reason == "no_cross_cluster_agreement"
    assert result.cluster_count == 1


def test_cross_cluster_agreement_is_verified():
    histories = {
        A: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET},
        B: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET},
        C: {C1: VoteChoice.BROKEN, C2: VoteChoice.BROKEN, C3: VoteChoice.BROKEN},
        D: {C1: VoteChoice.BROKEN, C2: VoteChoice.BROKEN, C3: VoteChoice.BROKEN},
    }
    votes = [(A, VoteChoice.MET), (B, VoteChoice.MET), (C, VoteChoice.MET), (D, VoteChoice.MET)]
    result = evaluate_bridging(votes, histories, category="civic")
    assert result.applied is True
    assert result.verdict == "met"
    assert result.cluster_count == 2
    assert result.winning_clusters == 2
    assert result.reason is None


def test_cold_start_falls_back_to_majority():
    votes = [(A, VoteChoice.MET), (B, VoteChoice.MET), (C, VoteChoice.MET), (D, VoteChoice.BROKEN)]
    result = evaluate_bridging(votes, {}, category="civic")
    assert result.applied is False
    assert result.verdict == "met"
    assert result.reason == "insufficient_history"
    assert result.clusters == []


def test_one_unknown_juror_forces_cold_start():
    histories = {
        A: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET},
        B: {C1: VoteChoice.MET, C2: VoteChoice.MET, C3: VoteChoice.MET},
    }
    votes = [(A, VoteChoice.MET), (B, VoteChoice.MET), (C, VoteChoice.MET)]
    result = evaluate_bridging(votes, histories, category="civic")
    assert result.applied is False
    assert result.verdict == "met"
    assert result.reason == "insufficient_history"


def test_vendor_keeps_majority_rule():
    votes = [(A, VoteChoice.MET), (B, VoteChoice.MET), (C, VoteChoice.MET), (D, VoteChoice.BROKEN)]
    result = evaluate_bridging(votes, _same_history([A, B, C, D]), category="vendor")
    assert result.applied is False
    assert result.verdict == "met"
    assert result.reason == "not_civic"


def test_tie_is_disputed_before_bridging():
    votes = [(A, VoteChoice.MET), (B, VoteChoice.BROKEN)]
    result = evaluate_bridging(votes, {}, category="civic")
    assert result.verdict == "disputed"
    assert result.reason == "no_majority"
