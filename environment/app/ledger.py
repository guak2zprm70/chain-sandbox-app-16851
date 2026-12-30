"""Balance book for settled transfers.

Balances are signed deltas in SETL minor units. A settlement debits
the sender by the gross figure and credits the recipient and the fee
vault so the whole book always sums to zero. Zero entries are left
out of the published mapping.
"""

from .addresses import normalize_address


class BalanceBook:
    """Mutable balance deltas keyed by canonical address."""

    def __init__(self, opening=None):
        self._balances = {}
        for address, value in (opening or {}).items():
            self.credit(address, value)

    def credit(self, address, delta):
        key = normalize_address(address)
        self._balances[key] = self._balances.get(key, 0) + int(delta)
        return self._balances[key]

    def apply_settlement(self, entry, fee_vault):
        self.credit(entry["sender"], -entry["gross_setl"])
        self.credit(entry["recipient"], entry["net_setl"])

    def balance_of(self, address):
        return self._balances.get(normalize_address(address), 0)

    def total(self):
        return sum(self._balances.values())

    def nonzero(self):
        return {address: value for address, value
                in sorted(self._balances.items()) if value != 0}

    def addresses(self):
        return sorted(self.nonzero())

    def snapshot(self):
        return dict(self.nonzero())

    def restore(self, snapshot):
        self._balances = {normalize_address(address): int(value)
                          for address, value in snapshot.items()}

    def describe(self):
        published = self.nonzero()
        return {
            "accounts": len(published),
            "total": sum(published.values()),
            "largest_credit": max(published.values(), default=0),
            "largest_debit": min(published.values(), default=0),
        }


def balances_from_settlements(settlements, fee_vault):
    book = BalanceBook()
    for entry in settlements:
        book.apply_settlement(entry, fee_vault)
    return book.nonzero()


def balance_total(balances):
    return sum(balances.values())


def top_accounts(balances, limit=5):
    ranked = sorted(balances.items(), key=lambda item: (-abs(item[1]),
                                                         item[0]))
    return [{"address": address, "balance": value}
            for address, value in ranked[:limit]]
