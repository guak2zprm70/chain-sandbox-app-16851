"""Address and transaction hash handling for the settlement ledger.

Legacy records carry checksummed mixed case addresses. The ledger
works with one canonical lowercase form so that nonce sequences and
balances never split across spellings of the same account.
"""

import hashlib

ZERO_ADDRESS = "0x" + "0" * 40
ADDRESS_HEX_LENGTH = 40
TX_HASH_HEX_LENGTH = 64


def normalize_address(value):
    """Return the lowercase canonical form of an address."""
    if not isinstance(value, str):
        raise ValueError("invalid_address")
    return value.strip().lower()


def normalize_tx_hash(value):
    """Return the lowercase canonical form of a transaction hash."""
    if not isinstance(value, str):
        raise ValueError("invalid_tx_hash")
    return value.strip().lower()


def is_zero_address(value):
    try:
        return normalize_address(value) == ZERO_ADDRESS
    except ValueError:
        return False


def short_address(value):
    """Compact display form keeping the head and tail visible."""
    text = normalize_address(value)
    if len(text) <= 14:
        return text
    return text[:8] + "..." + text[-6:]


def short_tx_hash(value):
    text = normalize_tx_hash(value)
    if len(text) <= 18:
        return text
    return text[:10] + "..." + text[-8:]


def address_fingerprint(value):
    """Stable short fingerprint for logs that avoid full addresses."""
    digest = hashlib.sha256(normalize_address(value).encode("utf-8"))
    return digest.hexdigest()[:16]


def same_account(left, right):
    """True when two spellings name the same account."""
    try:
        return normalize_address(left) == normalize_address(right)
    except ValueError:
        return False


def sort_addresses(values):
    """Canonical sorted unique address list."""
    return sorted({normalize_address(value) for value in values})


def describe_address(value):
    return {
        "address": normalize_address(value),
        "short": short_address(value),
        "fingerprint": address_fingerprint(value),
        "is_zero": is_zero_address(value),
    }
