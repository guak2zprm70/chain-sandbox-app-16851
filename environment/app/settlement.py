"""Legacy settlement importer, pre upgrade.

This is the starter engine shipped with the task. It reads legacy
records and produces a first pass ledger through the shared helper
modules, but it predates the upgrade rules in instruction.md. The
operations modules around it, persistence, cache, health and HTTP,
already run against real backing services when they are configured.
"""

from .addresses import ZERO_ADDRESS, normalize_address, normalize_tx_hash
from .amounts import parse_amount
from .checkpoint import GENESIS_STATE_HASH, next_state_hash, seal_state
from .checkpoint import unseal_state
from .config import DEFAULT_CONFIG, resolve_config
from .dedupe import SeenSlots
from .fees import convert_amount, fee_for_gross, totals_from_settlements
from .ledger import BalanceBook
from .merkle import compute_merkle_root, settlement_leaf
from .nonce import NonceTracker
from .reconciliation import reconcile_balances
from .validation import shape_ok

__all__ = [
    "CheckpointedMigrator",
    "DEFAULT_CONFIG",
    "GENESIS_STATE_HASH",
    "ZERO_ADDRESS",
    "compute_merkle_root",
    "migrate_batch",
    "normalize_address",
    "normalize_tx_hash",
    "parse_amount",
    "reconcile",
    "resolve_config",
    "settlement_leaf",
]


def reconcile(expected_balances, result):
    return reconcile_balances(expected_balances, result)


def migrate_batch(records, config=None):
    cfg = resolve_config(config)
    records = list(records)
    settlements = []
    rejected = []
    book = BalanceBook()
    slots = SeenSlots()
    nonces = NonceTracker(cfg.get("starting_nonces"))
    for record in records:
        if not shape_ok(record):
            rejected.append({
                "tx_hash": str(record.get("tx_hash", ""))
                if isinstance(record, dict) else "",
                "log_index": record.get("log_index", 0)
                if isinstance(record, dict) else 0,
                "reason": "malformed_record",
            })
            continue
        slots.claim(record)
        nonces.observe(record["sender"], record["nonce"])
        amount_minor = parse_amount(record["amount"])
        gross, dust = convert_amount(amount_minor, record["denom"])
        fee = fee_for_gross(gross, cfg["fee_bps"])
        entry = {
            "tx_hash": normalize_tx_hash(record["tx_hash"]),
            "log_index": record["log_index"],
            "block_number": record["block_number"],
            "sender": normalize_address(record["sender"]),
            "recipient": normalize_address(record["recipient"]),
            "denom_in": record["denom"],
            "amount_minor_in": amount_minor,
            "gross_setl": gross,
            "fee_setl": fee,
            "net_setl": gross - fee,
            "dust_fifths": dust,
            "nonce": record["nonce"],
        }
        entry["leaf"] = settlement_leaf(entry)
        settlements.append(entry)
        book.apply_settlement(entry, cfg["fee_vault"])
    totals = totals_from_settlements(settlements)
    summary = {
        "input_count": len(records),
        "settled_count": len(settlements),
        "pending_count": 0,
        "rejected_count": len(rejected),
        "duplicate_count": 0,
        "orphaned_count": 0,
        "total_gross_setl": totals["total_gross_setl"],
        "total_net_setl": totals["total_net_setl"],
        "total_fees_setl": totals["total_fees_setl"],
        "total_dust_fifths": totals["total_dust_fifths"],
        "merkle_root": compute_merkle_root(settlements),
    }
    return {
        "settlements": settlements,
        "pending": [],
        "rejected": rejected,
        "balances": book.nonzero(),
        "summary": summary,
    }


class CheckpointedMigrator:
    """Starter chunk wrapper keeping records in memory."""

    def __init__(self, config=None):
        self.config = config
        self.records = []
        self.chunk_index = 0
        self.state_hash = GENESIS_STATE_HASH

    def add_chunk(self, records):
        chunk = list(records)
        self.state_hash = next_state_hash(self.state_hash, chunk)
        self.records.extend(chunk)
        self.chunk_index += 1
        result = migrate_batch(self.records, self.config)
        summary = result["summary"]
        return {
            "chunk_index": self.chunk_index,
            "processed_total": len(self.records),
            "settled_total": summary["settled_count"],
            "pending_total": summary["pending_count"],
            "rejected_total": summary["rejected_count"],
            "state_hash": self.state_hash,
        }

    def export_state(self):
        return seal_state({
            "config": resolve_config(self.config),
            "chunk_index": self.chunk_index,
            "input_count": len(self.records),
            "state_hash": self.state_hash,
            "records": self.records,
        })

    @classmethod
    def from_state(cls, state):
        body = unseal_state(state)
        migrator = cls(body.get("config"))
        migrator.records = list(body.get("records", []))
        migrator.chunk_index = body.get("chunk_index", 0)
        migrator.state_hash = body.get("state_hash", GENESIS_STATE_HASH)
        return migrator

    def finalize(self):
        result = migrate_batch(self.records, self.config)
        result["checkpoint"] = {
            "chunks": self.chunk_index,
            "state_hash": self.state_hash,
        }
        return result
