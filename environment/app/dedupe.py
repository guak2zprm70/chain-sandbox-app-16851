"""Duplicate slot tracking for replay protection.

The pair of transaction hash and log index identifies one settlement
slot. The first record to claim a slot stores a payload fingerprint
so a later arrival can be told apart as an exact repeat or as a
conflicting reuse of the same slot.
"""

from .serialization import checksum_of
from .validation import record_identity

FINGERPRINT_FIELDS = (
    "sender",
    "recipient",
    "amount",
    "denom",
    "nonce",
    "block_number",
)


def payload_fingerprint(record):
    payload = {}
    for field in FINGERPRINT_FIELDS:
        value = record.get(field)
        if isinstance(value, str):
            value = value.strip().lower()
        payload[field] = value
    return checksum_of(payload)


class SeenSlots:
    """Registry of claimed settlement slots and their fingerprints."""

    def __init__(self, opening=None):
        self._slots = {}
        for key, fingerprint in (opening or {}).items():
            tx_hash, _, log_index = key.partition(":")
            self._slots[(tx_hash, int(log_index))] = fingerprint

    def claim(self, record):
        """Register a record slot and report how it relates."""
        key = record_identity(record)
        fingerprint = payload_fingerprint(record)
        self._slots[key] = fingerprint
        return "new"

    def seen(self, record):
        return record_identity(record) in self._slots

    def fingerprint_of(self, record):
        return self._slots.get(record_identity(record))

    def count(self):
        return len(self._slots)

    def snapshot(self):
        return {f"{tx_hash}:{log_index}": fingerprint
                for (tx_hash, log_index), fingerprint
                in sorted(self._slots.items())}

    def restore(self, snapshot):
        self._slots = {}
        for key, fingerprint in (snapshot or {}).items():
            tx_hash, _, log_index = key.partition(":")
            self._slots[(tx_hash, int(log_index))] = fingerprint

    def describe(self):
        return {"claimed_slots": self.count(),
                "sample": list(self.snapshot())[:3]}
