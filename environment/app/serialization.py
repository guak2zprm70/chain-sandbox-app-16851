"""Canonical JSON helpers shared by checkpoints, audit and exports.

Several parts of the migration hash JSON documents. They must all use
the same byte representation, so the canonical form lives here: sorted
keys, compact separators, and a trailing newline only where a file is
written for a human reader.
"""

import hashlib
import json


def canonical_json(value):
    """Deterministic JSON text for hashing and comparison."""
    return json.dumps(value, sort_keys=True, default=str)


def pretty_json(value):
    """Indented JSON text for files and terminal output."""
    return json.dumps(value, indent=2, sort_keys=True, default=str) + "\n"


def checksum_of(value):
    """SHA-256 hex digest of the canonical JSON form."""
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def digest_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def digest_bytes(payload):
    return hashlib.sha256(payload).hexdigest()


def load_json_text(text):
    """Parse JSON text, raising ValueError with a stable message."""
    try:
        return json.loads(text)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid_json") from exc


def json_round_trip(value):
    """Return the value as it survives a JSON encode and decode."""
    return json.loads(canonical_json(value))


def is_json_safe(value):
    try:
        json.dumps(value)
    except (TypeError, ValueError):
        return False
    return True


def freeze(value):
    """Hashable snapshot of a JSON shaped value."""
    return canonical_json(value)


def thaw(snapshot):
    return json.loads(snapshot)


def merge_mappings(base, overlay):
    """Shallow merge where overlay keys win, inputs left untouched."""
    merged = dict(base)
    merged.update(overlay)
    return merged


def pick(mapping, keys):
    """Subset of a mapping in the requested key order."""
    return {key: mapping[key] for key in keys if key in mapping}


def omit(mapping, keys):
    dropped = set(keys)
    return {key: value for key, value in mapping.items()
            if key not in dropped}
