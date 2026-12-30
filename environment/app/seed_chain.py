"""Deterministic synthetic legacy chain snapshot.

Every address and hash below is derived from a fixed seed string with
SHA-256. No real account, customer record, or production export is used.
Run as a module to print the migration summary for the seeded snapshot:

    python3 -m app.seed_chain
"""

import hashlib
import json

from .settlement import migrate_batch

SEED = 16851
UPGRADE_BLOCK = 100


def _address(label):
    digest = hashlib.sha256(f"seed-{SEED}-{label}".encode("utf-8")).hexdigest()
    return "0x" + digest[:40]


def _tx_hash(label):
    digest = hashlib.sha256(f"seed-{SEED}-tx-{label}".encode("utf-8")).hexdigest()
    return "0x" + digest


def build_snapshot():
    """Return (records, config) for the seeded migration rehearsal."""
    alice = _address("alice")
    bob = _address("bob")
    carol = _address("carol")
    dave = _address("dave")
    frozen = _address("frozen-vault")
    records = []

    def add(label, block, sender, recipient, amount, denom, nonce,
            confirmations=30, status="canonical", log_index=0, tx_index=0):
        records.append({
            "tx_hash": _tx_hash(label),
            "log_index": log_index,
            "block_number": block,
            "tx_index": tx_index,
            "sender": sender,
            "recipient": recipient,
            "amount": amount,
            "denom": denom,
            "nonce": nonce,
            "confirmations": confirmations,
            "status": status,
        })

    # Pre upgrade LEG settlements, converted at four fifths into SETL.
    add("leg-1", 90, alice, bob, "125.500000", "LEG", 0)
    add("leg-2", 92, bob, carol, "40.000003", "LEG", 0)
    add("leg-3", 95, carol, alice, "7.250000", "LEG", 0)
    # An orphaned fork record that must never settle.
    add("fork-1", 96, alice, dave, "999.000000", "LEG", 1, status="orphaned")
    # Post upgrade SETL settlements.
    add("setl-1", 101, alice, bob, "80.000000", "SETL", 1)
    add("setl-2", 103, bob, dave, "12.345678", "SETL", 1)
    add("setl-3", 104, dave, carol, "3.000001", "SETL", 0)
    # Exact replay of setl-1, counted as a duplicate.
    records.append(dict(records[4]))
    # Still inside the finality window, so it stays pending.
    add("pending-1", 118, carol, dave, "5.000000", "SETL", 1,
        confirmations=4)
    # Frozen counterparty, rejected outright.
    add("frozen-1", 119, alice, frozen, "9.000000", "SETL", 2)
    # Retired denomination after the upgrade block.
    add("retired-1", 120, bob, alice, "1.000000", "LEG", 2)

    config = {
        "upgrade_block": UPGRADE_BLOCK,
        "finality_depth": 12,
        "fee_bps": 25,
        "frozen_addresses": [frozen],
    }
    return records, config


def build_large_snapshot(count=600):
    """Deterministic large scale rehearsal snapshot.

    Twelve senders settle sequential nonces after the upgrade block.
    Orphaned fork copies, exact duplicates, and pending records are
    appended so the accounting identity is exercised at scale.
    """
    senders = [_address(f"large-{index}") for index in range(12)]
    records = []
    for i in range(count):
        sender = senders[i % 12]
        recipient = senders[(i + 1) % 12]
        records.append({
            "tx_hash": _tx_hash(f"large-{i}"),
            "log_index": 0,
            "block_number": 1010 + i // 50,
            "tx_index": i % 50,
            "sender": sender,
            "recipient": recipient,
            "amount": f"{(i % 97) + 1}.{(i * 37) % 1000000:06d}",
            "denom": "SETL",
            "nonce": i // 12,
            "confirmations": 20,
            "status": "canonical",
        })
        if i % 100 == 99:
            fork = dict(records[-1])
            fork["tx_hash"] = _tx_hash(f"large-fork-{i}")
            fork["status"] = "orphaned"
            records.append(fork)
    records.extend(dict(record) for record in records[:10])
    for j in range(5):
        records.append({
            "tx_hash": _tx_hash(f"large-pending-{j}"),
            "log_index": 0,
            "block_number": 1030 + j,
            "tx_index": 0,
            "sender": senders[0],
            "recipient": senders[1],
            "amount": "1.000000",
            "denom": "SETL",
            "nonce": count // 12 + j,
            "confirmations": 2,
            "status": "canonical",
        })
    config = {"upgrade_block": 1000, "finality_depth": 12, "fee_bps": 25}
    return records, config


def main():
    records, config = build_snapshot()
    result = migrate_batch(records, config)
    print(json.dumps(result["summary"], indent=2, sort_keys=True))
    large_records, large_config = build_large_snapshot()
    large = migrate_batch(large_records, large_config)
    print(json.dumps(large["summary"], indent=2, sort_keys=True))


if __name__ == "__main__":
    main()


def describe_snapshot():
    """Counts by status and denomination for the seeded snapshot."""
    records, config = build_snapshot()
    counts = {}
    for record in records:
        key = record["status"] + ":" + record["denom"]
        counts[key] = counts.get(key, 0) + 1
    return {
        "seed": SEED,
        "upgrade_block": UPGRADE_BLOCK,
        "record_count": len(records),
        "counts": dict(sorted(counts.items())),
        "config": config,
    }


def describe_large_snapshot(count=600):
    records, config = build_large_snapshot(count)
    senders = sorted({record["sender"] for record in records})
    return {
        "seed": SEED,
        "record_count": len(records),
        "sender_count": len(senders),
        "config": config,
    }
