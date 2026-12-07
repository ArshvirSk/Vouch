import uuid

from app.models.vote import VoteChoice
from app.services.bridging import build_histories, count_winning_clusters

A = uuid.uuid4()
B = uuid.uuid4()
C = uuid.uuid4()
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
        A: {C1: VoteChoice.MET, C2: VoteChoice.MET},
        B: {C1: VoteChoice.MET, C2: VoteChoice.MET},
        C: {C1: VoteChoice.BROKEN, C2: VoteChoice.BROKEN},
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
