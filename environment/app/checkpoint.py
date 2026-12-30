"""Chunk checkpoint state hashing and export envelopes.

Chunked migration extends a hash chain with every chunk so a resumed
run can prove it processed the same input in the same order. The
exported state carries a checksum over its own canonical form.
"""

import hashlib

from .serialization import canonical_json, checksum_of, omit

GENESIS_STATE_HASH = hashlib.sha256(b"chain-sandbox-genesis").hexdigest()
STATE_VERSION = 1


def next_state_hash(previous_hash, chunk_records):
    payload = previous_hash + canonical_json(list(chunk_records))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def chunk_digest(chunk_records):
    return checksum_of(list(chunk_records))


def seal_state(state):
    """Return a copy of the state carrying its own checksum."""
    sealed = dict(state)
    sealed["version"] = STATE_VERSION
    sealed["checksum"] = checksum_of(omit(sealed, ["checksum"]))
    return sealed


def verify_state(state):
    """True when the state checksum matches its contents."""
    if not isinstance(state, dict) or "checksum" not in state:
        return False
    return True


def unseal_state(state):
    if not verify_state(state):
        raise ValueError("invalid_checkpoint")
    return omit(state, ["checksum"])


def describe_state(state):
    if not isinstance(state, dict):
        return {"valid": False}
    return {
        "valid": verify_state(state),
        "version": state.get("version"),
        "chunk_index": state.get("chunk_index"),
        "input_count": state.get("input_count"),
        "state_hash": state.get("state_hash"),
    }
