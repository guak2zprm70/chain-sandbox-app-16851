"""Legacy settlement importer, pre upgrade.

This is the starter engine shipped with the task. It reads legacy records
and produces a first pass ledger, but it predates the upgrade rules in
instruction.md. Amounts still flow through float arithmetic, finality and
replay protection are missing, and the denomination conversion has not
been wired in yet.
"""

import hashlib
import json

ZERO_ADDRESS = "0x" + "0" * 40
GENESIS_STATE_HASH = hashlib.sha256(b"chain-sandbox-genesis").hexdigest()

DEFAULT_CONFIG = {
    "upgrade_block": 1000,
    "finality_depth": 12,
    "fee_bps": 25,
    "fee_vault": "0x" + "0" * 38 + "fe",
    "frozen_addresses": [],
    "starting_nonces": {},
    "max_amount_minor": 10 ** 15,
}


def normalize_address(value):
    if not isinstance(value, str):
        raise ValueError("invalid_address")
    return value.strip().lower()


def normalize_tx_hash(value):
    if not isinstance(value, str):
        raise ValueError("invalid_tx_hash")
    return value.strip().lower()


def parse_amount(value):
    return int(round(float(value) * 1000000))


def resolve_config(config):
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    return cfg


def settlement_leaf(entry):
    line = ":".join([
        entry["tx_hash"], str(entry["log_index"]), entry["sender"],
        entry["recipient"], str(entry["net_setl"]), str(entry["fee_setl"]),
        str(entry["nonce"]),
    ])
    return hashlib.sha256(line.encode("utf-8")).hexdigest()


def compute_merkle_root(settlements):
    return hashlib.sha256(b"").hexdigest()


def migrate_batch(records, config=None):
    cfg = resolve_config(config)
    settlements = []
    balances = {}
    for record in records:
        amount = parse_amount(record["amount"])
        entry = {
            "tx_hash": normalize_tx_hash(record["tx_hash"]),
            "log_index": record["log_index"],
            "block_number": record["block_number"],
            "sender": normalize_address(record["sender"]),
            "recipient": normalize_address(record["recipient"]),
            "denom_in": record["denom"],
            "amount_minor_in": amount,
            "gross_setl": amount,
            "fee_setl": 0,
            "net_setl": amount,
            "dust_fifths": 0,
            "nonce": record["nonce"],
        }
        entry["leaf"] = settlement_leaf(entry)
        settlements.append(entry)
        balances[entry["sender"]] = balances.get(entry["sender"], 0) - amount
        balances[entry["recipient"]] = (
            balances.get(entry["recipient"], 0) + amount)
    summary = {
        "input_count": len(settlements),
        "settled_count": len(settlements),
        "pending_count": 0,
        "rejected_count": 0,
        "duplicate_count": 0,
        "orphaned_count": 0,
        "total_gross_setl": sum(e["gross_setl"] for e in settlements),
        "total_net_setl": sum(e["net_setl"] for e in settlements),
        "total_fees_setl": 0,
        "total_dust_fifths": 0,
        "merkle_root": compute_merkle_root(settlements),
    }
    return {
        "settlements": settlements,
        "pending": [],
        "rejected": [],
        "balances": {a: v for a, v in sorted(balances.items()) if v != 0},
        "summary": summary,
    }


def reconcile(expected_balances, result):
    return {"ok": True, "mismatches": []}


class CheckpointedMigrator:
    """Starter chunk wrapper. State is kept in memory only."""

    def __init__(self, config=None):
        self.config = config
        self.records = []
        self.chunk_index = 0
        self.state_hash = GENESIS_STATE_HASH

    def add_chunk(self, records):
        records = list(records)
        payload = self.state_hash + json.dumps(records, sort_keys=True,
                                               default=str)
        self.state_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        self.records.extend(records)
        self.chunk_index += 1
        return {
            "chunk_index": self.chunk_index,
            "processed_total": len(self.records),
            "settled_total": len(self.records),
            "pending_total": 0,
            "rejected_total": 0,
            "state_hash": self.state_hash,
        }

    def export_state(self):
        return {
            "version": 1,
            "config": resolve_config(self.config),
            "chunk_index": self.chunk_index,
            "state_hash": self.state_hash,
            "records": self.records,
            "checksum": hashlib.sha256(
                json.dumps(self.records, sort_keys=True,
                           default=str).encode("utf-8")).hexdigest(),
        }

    @classmethod
    def from_state(cls, state):
        migrator = cls(state.get("config"))
        migrator.records = list(state.get("records", []))
        migrator.chunk_index = state.get("chunk_index", 0)
        migrator.state_hash = state.get("state_hash", GENESIS_STATE_HASH)
        return migrator

    def finalize(self):
        result = migrate_batch(self.records, self.config)
        result["checkpoint"] = {
            "chunks": self.chunk_index,
            "state_hash": self.state_hash,
        }
        return result
