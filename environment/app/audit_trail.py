"""Append only audit trail with a hash chain over events.

Each operational event records its kind, a small detail mapping and
the digest of the previous event, so a later reader can detect a
missing or reordered entry. The trail stays in memory and is handed
to reporting and persistence as plain JSON safe dictionaries.
"""

import hashlib

from .serialization import canonical_json

GENESIS_DIGEST = hashlib.sha256(b"chain-sandbox-audit").hexdigest()


class AuditTrail:
    def __init__(self):
        self._events = []
        self._last_digest = GENESIS_DIGEST

    def append(self, kind, detail=None):
        event = {
            "index": len(self._events) + 1,
            "kind": str(kind),
            "detail": dict(detail or {}),
            "previous": self._last_digest,
        }
        event["digest"] = hashlib.sha256(
            canonical_json(event).encode("utf-8")).hexdigest()
        self._events.append(event)
        self._last_digest = event["digest"]
        return dict(event)

    def events(self):
        return [dict(event) for event in self._events]

    def count(self):
        return len(self._events)

    def last_digest(self):
        return self._last_digest

    def verify(self):
        previous = GENESIS_DIGEST
        for event in self._events:
            if event["previous"] != previous:
                return False
            body = {key: event[key]
                    for key in ("index", "kind", "detail", "previous")}
            digest = hashlib.sha256(
                canonical_json(body).encode("utf-8")).hexdigest()
            if digest != event["digest"]:
                return False
            previous = digest
        return True

    def describe(self):
        return {
            "events": self.count(),
            "last_digest": self._last_digest,
            "chain_valid": self.verify(),
            "kinds": [event["kind"] for event in self._events],
        }


def trail_for_result(result):
    trail = AuditTrail()
    summary = result.get("summary", {})
    trail.append("migration_started",
                 {"input_count": summary.get("input_count", 0)})
    trail.append("migration_finished",
                 {"settled_count": summary.get("settled_count", 0),
                  "merkle_root": summary.get("merkle_root")})
    return trail
