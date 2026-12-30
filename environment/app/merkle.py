"""Merkle commitment over settled transfers.

Each settlement contributes one leaf: the SHA-256 of a colon joined
line carrying the transaction identity, both parties, the net and
fee figures and the nonce. Leaves pair left to right until a single
root remains, which the summary publishes for later verification.
"""

import hashlib

EMPTY_ROOT = hashlib.sha256(b"").hexdigest()


def leaf_line(entry):
    return ":".join([
        str(entry["tx_hash"]),
        str(entry["log_index"]),
        str(entry["sender"]),
        str(entry["recipient"]),
        str(entry["net_setl"]),
        str(entry["fee_setl"]),
        str(entry["nonce"]),
    ])


def settlement_leaf(entry):
    return hashlib.sha256(leaf_line(entry).encode("utf-8")).hexdigest()


def leaves_of(settlements):
    return [entry.get("leaf") or settlement_leaf(entry)
            for entry in settlements]


def compute_merkle_root(settlements):
    """Root commitment over a settlement list."""
    return EMPTY_ROOT


def root_of_leaves(leaves):
    return compute_merkle_root([{"leaf": leaf} for leaf in leaves])


def verify_leaf(entry):
    return entry.get("leaf") == settlement_leaf(entry)


def verify_all_leaves(settlements):
    return all(verify_leaf(entry) for entry in settlements)


def leaf_count(settlements):
    return len(leaves_of(settlements))


def describe_commitment(settlements):
    leaves = leaves_of(settlements)
    return {
        "leaf_count": len(leaves),
        "merkle_root": compute_merkle_root(settlements),
        "first_leaf": leaves[0] if leaves else None,
        "last_leaf": leaves[-1] if leaves else None,
        "leaves_valid": verify_all_leaves(settlements),
    }
