import pytest
from web3 import Web3

from app.tasks.anchor import _build_merkle_root, build_merkle_proof


def leaf(label: str) -> str:
    return Web3.keccak(text=label).hex()


def verify(leaf_hash: str, proof: list[dict], root: str) -> bool:
    current = bytes.fromhex(leaf_hash.removeprefix("0x"))
    for step in proof:
        sibling = bytes.fromhex(step["hash"])
        if step["position"] == "right":
            current = Web3.keccak(current + sibling)
        else:
            current = Web3.keccak(sibling + current)
    return current.hex().removeprefix("0x") == root.removeprefix("0x")


def test_single_leaf_proof_is_empty():
    leaves = [leaf("only")]
    root = _build_merkle_root(leaves)
    proof = build_merkle_proof(leaves, 0)
    assert proof == []
    assert verify(leaves[0], proof, root)


def test_every_leaf_verifies_for_three_leaves():
    leaves = [leaf("a"), leaf("b"), leaf("c")]
    root = _build_merkle_root(leaves)
    for index, value in enumerate(leaves):
        proof = build_merkle_proof(leaves, index)
        assert verify(value, proof, root), f"leaf {index} failed"


def test_proof_has_expected_sibling_positions():
    leaves = [leaf("a"), leaf("b"), leaf("c"), leaf("d")]
    proof = build_merkle_proof(leaves, 1)
    assert proof[0] == {"position": "left", "hash": leaves[0]}
    assert proof[1]["position"] == "right"


def test_proof_rejects_bad_index():
    with pytest.raises(IndexError):
        build_merkle_proof([leaf("a")], 5)
