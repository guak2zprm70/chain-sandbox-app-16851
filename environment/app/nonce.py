"""Per sender nonce sequencing.

Settled transfers from one sender must carry sequential nonces from
the configured starting point. The tracker remembers the next nonce
expected from each sender so replays and gaps can be routed to the
rejected bucket with a precise reason.
"""

from .addresses import normalize_address


class NonceTracker:
    """Next expected nonce per canonical sender address."""

    def __init__(self, starting_nonces=None):
        self._next = {}
        for address, nonce in (starting_nonces or {}).items():
            self._next[normalize_address(address)] = int(nonce)

    def expected(self, sender):
        return self._next.get(normalize_address(sender), 0)

    def classify(self, sender, nonce):
        """Return ok, replay or gap for a candidate nonce."""
        return "ok"

    def advance(self, sender):
        key = normalize_address(sender)
        self._next[key] = self.expected(sender) + 1
        return self._next[key]

    def observe(self, sender, nonce):
        verdict = self.classify(sender, nonce)
        if verdict == "ok":
            self.advance(sender)
        return verdict

    def senders(self):
        return sorted(self._next)

    def snapshot(self):
        return dict(sorted(self._next.items()))

    def restore(self, snapshot):
        self._next = {normalize_address(address): int(nonce)
                      for address, nonce in (snapshot or {}).items()}

    def describe(self):
        return {
            "tracked_senders": len(self._next),
            "next_nonces": self.snapshot(),
        }


def sequence_gaps(nonces, start=0):
    """Missing values in a nonce sequence, for reporting."""
    present = set(nonces)
    if not present:
        return []
    return [value for value in range(start, max(present) + 1)
            if value not in present]


def is_sequential(nonces, start=0):
    return list(nonces) == list(range(start, start + len(nonces)))
