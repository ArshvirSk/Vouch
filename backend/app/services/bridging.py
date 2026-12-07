"""Bridging verification for jury verdicts.

A plain majority can be captured by one like-minded bloc. This module groups
jurors by how often they have voted together on previously resolved
commitments: two jurors are linked when they have at least ``min_shared``
shared ballots and agree on at least ``agreement_threshold`` of them. A
verdict needs support from at least two clusters.

Bootstrap behaviour: jurors with no (or too little) shared history are
treated as independent clusters. That lets a fresh jury decide, while a
known bloc that has always voted together collapses into one cluster and
cannot carry a verdict alone.
"""

import uuid
from collections import defaultdict
from itertools import combinations

from app.models.vote import VoteChoice

MIN_SHARED_BALLOTS = 2
AGREEMENT_THRESHOLD = 0.7


class _UnionFind:
    def __init__(self, items: list[uuid.UUID]):
        self.parent = {item: item for item in items}

    def find(self, item: uuid.UUID) -> uuid.UUID:
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != item:
            parent = self.parent[item]
            self.parent[item] = root
            item = parent
        return root

    def union(self, a: uuid.UUID, b: uuid.UUID) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def count_winning_clusters(
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]],
    winners: list[uuid.UUID],
    *,
    min_shared: int = MIN_SHARED_BALLOTS,
    agreement_threshold: float = AGREEMENT_THRESHOLD,
) -> int:
    """Return the number of distinct voting blocs among the winning jurors.

    ``histories`` maps juror id -> {commitment id: vote} for resolved
    commitments other than the one being decided.
    """
    unique_winners = list(dict.fromkeys(winners))
    if not unique_winners:
        return 0

    uf = _UnionFind(unique_winners)
    for a, b in combinations(unique_winners, 2):
        a_history = histories.get(a, {})
        b_history = histories.get(b, {})
        shared = set(a_history) & set(b_history)
        if len(shared) < min_shared:
            continue
        agree = sum(1 for c in shared if a_history[c] == b_history[c])
        if agree / len(shared) >= agreement_threshold:
            uf.union(a, b)

    return len({uf.find(w) for w in unique_winners})


def build_histories(
    rows: list[tuple[uuid.UUID, uuid.UUID, VoteChoice]],
) -> dict[uuid.UUID, dict[uuid.UUID, VoteChoice]]:
    """Group (juror, commitment, vote) rows by juror."""
    histories: dict[uuid.UUID, dict[uuid.UUID, VoteChoice]] = defaultdict(dict)
    for juror_id, commitment_id, vote in rows:
        histories[juror_id][commitment_id] = vote
    return dict(histories)
