"""Behavior suite for the settlement migration contract."""

import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "environment"))

from app.settlement import (  # noqa: E402
    CheckpointedMigrator,
    compute_merkle_root,
    migrate_batch,
    normalize_address,
    normalize_tx_hash,
    parse_amount,
    reconcile,
)
from app.cli import main as cli_main  # noqa: E402
from app.exporter import rejected_csv, settlements_csv, summary_markdown  # noqa: E402
from app.seed_chain import build_large_snapshot, build_snapshot  # noqa: E402

ALICE = "0x" + "a" * 40
BOB = "0x" + "b" * 40
CAROL = "0x" + "c" * 40
DAVE = "0x" + "d" * 40
VAULT = "0x" + "0" * 38 + "fe"
ZERO = "0x" + "0" * 40
_counter = [0]


def tx_hash():
    _counter[0] += 1
    return "0x" + format(_counter[0], "064x")


def record(**overrides):
    base = {
        "tx_hash": tx_hash(),
        "log_index": 0,
        "block_number": 1010,
        "tx_index": 0,
        "sender": ALICE,
        "recipient": BOB,
        "amount": "10.000000",
        "denom": "SETL",
        "nonce": 0,
        "confirmations": 20,
        "status": "canonical",
    }
    base.update(overrides)
    return base


def reasons(result):
    return [entry["reason"] for entry in result["rejected"]]


class ParseAndNormalizeTests(unittest.TestCase):
    def test_parse_whole_and_fraction(self):
        self.assertEqual(parse_amount("10"), 10000000)
        self.assertEqual(parse_amount("0.000001"), 1)
        self.assertEqual(parse_amount("12.345678"), 12345678)
        self.assertEqual(parse_amount("999999999999.999999"),
                         999999999999999999)
        self.assertEqual(parse_amount("0"), 0)

    def test_parse_rejects_bad_forms(self):
        for bad in ("1e3", "-5", "+5", "1,000", "", "1.1234567", ".5",
                    "5.", "  ", "abc", "01.5"):
            with self.assertRaises(ValueError, msg=bad):
                parse_amount(bad)

    def test_parse_rejects_non_strings(self):
        for bad in (10, 1.5, None, True):
            with self.assertRaises(ValueError):
                parse_amount(bad)

    def test_normalize_address_case(self):
        self.assertEqual(normalize_address("0x" + "A" * 40), ALICE)
        with self.assertRaises(ValueError):
            normalize_address("0x" + "a" * 39)
        with self.assertRaises(ValueError):
            normalize_address("a" * 40)
        with self.assertRaises(ValueError):
            normalize_address(None)

    def test_normalize_tx_hash(self):
        self.assertEqual(normalize_tx_hash("0x" + "F" * 64), "0x" + "f" * 64)
        with self.assertRaises(ValueError):
            normalize_tx_hash("0x" + "f" * 63)


class SettlementTests(unittest.TestCase):
    def test_basic_setl_fee_and_balances(self):
        result = migrate_batch([record()])
        entry = result["settlements"][0]
        self.assertEqual(entry["gross_setl"], 10000000)
        self.assertEqual(entry["fee_setl"], 25000)
        self.assertEqual(entry["net_setl"], 9975000)
        self.assertEqual(entry["dust_fifths"], 0)
        self.assertEqual(result["balances"][ALICE], -10000000)
        self.assertEqual(result["balances"][BOB], 9975000)
        self.assertEqual(result["balances"][VAULT], 25000)
        self.assertEqual(sum(result["balances"].values()), 0)
        self.assertEqual(result["summary"]["total_gross_setl"], 10000000)
        self.assertEqual(result["summary"]["total_net_setl"], 9975000)
        self.assertEqual(result["summary"]["total_fees_setl"], 25000)

    def test_leg_conversion_exact(self):
        result = migrate_batch([record(
            block_number=990, denom="LEG", amount="10.000000")])
        entry = result["settlements"][0]
        self.assertEqual(entry["gross_setl"], 8000000)
        self.assertEqual(entry["fee_setl"], 20000)
        self.assertEqual(entry["net_setl"], 7980000)
        self.assertEqual(entry["dust_fifths"], 0)

    def test_leg_conversion_dust_conservation(self):
        result = migrate_batch([record(
            block_number=990, denom="LEG", amount="0.000003")])
        entry = result["settlements"][0]
        self.assertEqual(entry["gross_setl"], 2)
        self.assertEqual(entry["dust_fifths"], 2)
        self.assertEqual(entry["gross_setl"] * 5 + entry["dust_fifths"],
                         entry["amount_minor_in"] * 4)
        self.assertEqual(result["summary"]["total_dust_fifths"], 2)

    def test_fee_floor_and_zero_fee_config(self):
        small = migrate_batch([record(amount="0.000100")])
        self.assertEqual(small["settlements"][0]["fee_setl"], 0)
        free = migrate_batch([record()], {"fee_bps": 0})
        self.assertEqual(free["settlements"][0]["net_setl"], 10000000)
        self.assertNotIn(VAULT, free["balances"])

    def test_custom_fee_vault(self):
        result = migrate_batch([record()], {"fee_vault": CAROL.upper().replace("0X", "0x")})
        self.assertEqual(result["balances"][CAROL], 25000)

    def test_denom_gates(self):
        early = migrate_batch([record(block_number=999, denom="SETL")])
        self.assertEqual(reasons(early), ["denom_not_active"])
        late = migrate_batch([record(block_number=1000, denom="LEG")])
        self.assertEqual(reasons(late), ["denom_retired"])
        at_upgrade = migrate_batch([record(block_number=1000, denom="SETL")])
        self.assertEqual(at_upgrade["summary"]["settled_count"], 1)
        unknown = migrate_batch([record(denom="XYZ")])
        self.assertEqual(reasons(unknown), ["unknown_denom"])

    def test_finality_pending_boundary(self):
        pending = migrate_batch([record(confirmations=11)])
        self.assertEqual(pending["summary"]["pending_count"], 1)
        self.assertEqual(pending["pending"][0]["required_confirmations"], 12)
        self.assertEqual(pending["balances"], {})
        settled = migrate_batch([record(confirmations=12)])
        self.assertEqual(settled["summary"]["settled_count"], 1)

    def test_orphaned_excluded_and_slot_free(self):
        orphan = record(status="orphaned", amount="99.000000")
        canonical = dict(orphan, status="canonical", amount="10.000000")
        result = migrate_batch([orphan, canonical])
        self.assertEqual(result["summary"]["orphaned_count"], 1)
        self.assertEqual(result["summary"]["settled_count"], 1)
        self.assertEqual(result["settlements"][0]["gross_setl"], 10000000)

    def test_duplicate_exact_and_conflict(self):
        first = record()
        result = migrate_batch([first, dict(first)])
        self.assertEqual(result["summary"]["duplicate_count"], 1)
        self.assertEqual(result["summary"]["settled_count"], 1)
        conflict = migrate_batch([first, dict(first, amount="11.000000")])
        self.assertEqual(reasons(conflict), ["duplicate_conflict"])
        other_log = migrate_batch(
            [first, dict(first, log_index=1, nonce=1)])
        self.assertEqual(other_log["summary"]["settled_count"], 2)

    def test_pending_holds_duplicate_slot(self):
        first = record(confirmations=3)
        result = migrate_batch([first, dict(first)])
        self.assertEqual(result["summary"]["pending_count"], 1)
        self.assertEqual(result["summary"]["duplicate_count"], 1)

    def test_nonce_sequence_gap_and_replay(self):
        gap = migrate_batch([record(nonce=2)])
        self.assertEqual(reasons(gap), ["nonce_gap"])
        ok = migrate_batch([
            record(nonce=1, tx_index=1),
            record(nonce=0, tx_index=0),
        ])
        self.assertEqual(ok["summary"]["settled_count"], 2)
        replay = migrate_batch([
            record(nonce=0, tx_index=0),
            record(nonce=0, tx_index=1),
        ])
        self.assertEqual(reasons(replay), ["nonce_replay"])
        self.assertEqual(replay["summary"]["settled_count"], 1)

    def test_starting_nonce_and_case_insensitive_sender(self):
        result = migrate_batch(
            [record(sender="0x" + "A" * 40, nonce=7)],
            {"starting_nonces": {ALICE: 7}})
        self.assertEqual(result["summary"]["settled_count"], 1)
        self.assertEqual(result["settlements"][0]["sender"], ALICE)

    def test_pending_does_not_consume_nonce(self):
        result = migrate_batch([
            record(nonce=0, confirmations=2, tx_index=0),
            record(nonce=1, tx_index=1),
        ])
        self.assertEqual(result["summary"]["pending_count"], 1)
        self.assertEqual(reasons(result), ["nonce_gap"])

    def test_frozen_either_side(self):
        by_sender = migrate_batch([record()], {"frozen_addresses": [ALICE]})
        self.assertEqual(reasons(by_sender), ["frozen_account"])
        by_recipient = migrate_batch(
            [record()], {"frozen_addresses": ["0x" + "B" * 40]})
        self.assertEqual(reasons(by_recipient), ["frozen_account"])

    def test_address_and_self_transfer_rejections(self):
        self.assertEqual(reasons(migrate_batch(
            [record(recipient=ZERO)])), ["invalid_address"])
        self.assertEqual(reasons(migrate_batch(
            [record(sender="0x123")])), ["invalid_address"])
        self.assertEqual(reasons(migrate_batch(
            [record(recipient=ALICE)])), ["self_transfer"])
        self.assertEqual(reasons(migrate_batch(
            [record(tx_hash="0xzz")])), ["invalid_tx_hash"])

    def test_amount_rejections(self):
        self.assertEqual(reasons(migrate_batch(
            [record(amount="0.000000")])), ["invalid_amount"])
        self.assertEqual(reasons(migrate_batch(
            [record(amount="1e2")])), ["invalid_amount"])
        big = migrate_batch([record(amount="2000000000.000000")])
        self.assertEqual(reasons(big), ["amount_too_large"])
        capped = migrate_batch([record()], {"max_amount_minor": 9999999})
        self.assertEqual(reasons(capped), ["amount_too_large"])

    def test_malformed_records(self):
        missing = record()
        del missing["nonce"]
        self.assertEqual(reasons(migrate_batch([missing])),
                         ["malformed_record"])
        self.assertEqual(reasons(migrate_batch(
            [record(nonce=-1)])), ["malformed_record"])
        self.assertEqual(reasons(migrate_batch(
            [record(nonce=True)])), ["malformed_record"])
        self.assertEqual(reasons(migrate_batch(
            [record(status="weird")])), ["malformed_record"])
        self.assertEqual(reasons(migrate_batch(["nope"])),
                         ["malformed_record"])

    def test_canonical_ordering(self):
        later = record(block_number=1011, nonce=1)
        earlier = record(block_number=1010, nonce=0)
        result = migrate_batch([later, earlier])
        self.assertEqual(
            [e["block_number"] for e in result["settlements"]], [1010, 1011])
        shuffled = migrate_batch([earlier, later])
        self.assertEqual(result["summary"], shuffled["summary"])
        self.assertEqual(result["settlements"], shuffled["settlements"])

    def test_summary_accounting_identity(self):
        first = record(tx_index=0)
        records = [
            first,
            dict(first),
            record(tx_index=1, nonce=1, confirmations=1),
            record(tx_index=2, nonce=5),
            record(tx_index=3, status="orphaned"),
        ]
        summary = migrate_batch(records)["summary"]
        accounted = (summary["settled_count"] + summary["pending_count"]
                     + summary["rejected_count"]
                     + summary["duplicate_count"]
                     + summary["orphaned_count"])
        self.assertEqual(accounted, summary["input_count"])
        self.assertEqual(summary["input_count"], 5)

    def test_config_validation(self):
        for bad in ({"fee_bps": 1001}, {"fee_bps": -1},
                    {"finality_depth": -1}, {"upgrade_block": -5},
                    {"fee_vault": "0x123"},
                    {"frozen_addresses": ["nope"]},
                    {"starting_nonces": {ALICE: -1}},
                    {"max_amount_minor": 0}):
            with self.assertRaises(ValueError, msg=str(bad)):
                migrate_batch([record()], bad)

    def test_empty_batch(self):
        result = migrate_batch([])
        self.assertEqual(result["summary"]["settled_count"], 0)
        self.assertEqual(result["summary"]["merkle_root"],
                         hashlib.sha256(b"").hexdigest())
        self.assertEqual(result["balances"], {})


class MerkleAndReconcileTests(unittest.TestCase):
    def test_leaf_and_single_root(self):
        result = migrate_batch([record()])
        entry = result["settlements"][0]
        line = ":".join([entry["tx_hash"], "0", ALICE, BOB, "9975000",
                         "25000", "0"])
        self.assertEqual(entry["leaf"],
                         hashlib.sha256(line.encode()).hexdigest())
        self.assertEqual(result["summary"]["merkle_root"], entry["leaf"])

    def test_merkle_odd_leaf_duplication(self):
        records = [record(nonce=i, tx_index=i) for i in range(3)]
        result = migrate_batch(records)
        leaves = [bytes.fromhex(e["leaf"]) for e in result["settlements"]]
        left = hashlib.sha256(leaves[0] + leaves[1]).digest()
        right = hashlib.sha256(leaves[2] + leaves[2]).digest()
        expected = hashlib.sha256(left + right).hexdigest()
        self.assertEqual(compute_merkle_root(result["settlements"]), expected)

    def test_merkle_changes_with_amount(self):
        one = migrate_batch([record(amount="10.000000")])
        two = migrate_batch([record(amount="10.000001")])
        self.assertNotEqual(one["summary"]["merkle_root"],
                            two["summary"]["merkle_root"])

    def test_reconcile_ok_and_mismatch(self):
        result = migrate_batch([record()])
        ok = reconcile({ALICE: -10000000, BOB: 9975000, VAULT: 25000},
                       result)
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["mismatches"], [])
        bad = reconcile({ALICE: -10000000, BOB: 1}, result)
        self.assertFalse(bad["ok"])
        addresses = [m["address"] for m in bad["mismatches"]]
        self.assertEqual(addresses, sorted(addresses))
        self.assertIn(VAULT, addresses)

    def test_reconcile_case_insensitive(self):
        result = migrate_batch([record()])
        ok = reconcile({"0x" + "A" * 40: -10000000, BOB: 9975000,
                        VAULT: 25000}, result)
        self.assertTrue(ok["ok"])


class ChunkedMigrationTests(unittest.TestCase):
    def _records(self):
        return [
            record(block_number=990, denom="LEG", nonce=0, tx_index=0),
            record(block_number=1010, nonce=1, tx_index=0),
            record(block_number=1011, sender=BOB, recipient=CAROL,
                   nonce=0, tx_index=0, amount="2.500000"),
            record(block_number=1012, sender=CAROL, recipient=DAVE,
                   nonce=0, tx_index=0, confirmations=2),
        ]

    def test_chunked_matches_batch(self):
        records = self._records()
        batch = migrate_batch(records)
        migrator = CheckpointedMigrator()
        first = migrator.add_chunk(records[:2])
        second = migrator.add_chunk(records[2:])
        self.assertEqual(first["chunk_index"], 1)
        self.assertEqual(second["processed_total"], 4)
        self.assertNotEqual(first["state_hash"], second["state_hash"])
        final = migrator.finalize()
        self.assertEqual(final["settlements"], batch["settlements"])
        self.assertEqual(final["balances"], batch["balances"])
        self.assertEqual(final["summary"], batch["summary"])
        self.assertEqual(final["checkpoint"]["chunks"], 2)
        self.assertEqual(final["checkpoint"]["state_hash"],
                         second["state_hash"])

    def test_export_resume_round_trip(self):
        records = self._records()
        migrator = CheckpointedMigrator()
        migrator.add_chunk(records[:2])
        state = json.loads(json.dumps(migrator.export_state()))
        resumed = CheckpointedMigrator.from_state(state)
        resumed.add_chunk(records[2:])
        self.assertEqual(resumed.finalize()["summary"],
                         migrate_batch(records)["summary"])

    def test_resume_keeps_duplicate_and_nonce_state(self):
        records = self._records()
        migrator = CheckpointedMigrator()
        migrator.add_chunk(records[:2])
        resumed = CheckpointedMigrator.from_state(migrator.export_state())
        resumed.add_chunk([dict(records[1]),
                           record(block_number=1013, nonce=2)])
        final = resumed.finalize()
        self.assertEqual(final["summary"]["duplicate_count"], 1)
        self.assertEqual(final["summary"]["settled_count"], 3)

    def test_tampered_state_rejected(self):
        migrator = CheckpointedMigrator()
        migrator.add_chunk(self._records()[:1])
        state = migrator.export_state()
        state["input_count"] = 99
        with self.assertRaises(ValueError):
            CheckpointedMigrator.from_state(state)
        with self.assertRaises(ValueError):
            CheckpointedMigrator.from_state({"version": 1})

    def test_state_hash_chain_deterministic(self):
        records = self._records()
        one = CheckpointedMigrator()
        two = CheckpointedMigrator()
        self.assertEqual(one.add_chunk(records[:2])["state_hash"],
                         two.add_chunk(records[:2])["state_hash"])


class ScaleAndInterplayTests(unittest.TestCase):
    def test_large_batch_chunked_equivalence_and_conservation(self):
        senders = ["0x" + format(i + 1, "040x") for i in range(20)]
        records = []
        for i in range(2000):
            sender = senders[i % 20]
            records.append(record(
                block_number=1010 + i // 100,
                tx_index=i % 100,
                sender=sender,
                recipient=BOB,
                amount="1.000001",
                nonce=i // 20,
            ))
        batch = migrate_batch(records)
        self.assertEqual(batch["summary"]["settled_count"], 2000)
        self.assertEqual(sum(batch["balances"].values()), 0)
        self.assertEqual(
            batch["summary"]["total_gross_setl"],
            batch["summary"]["total_net_setl"]
            + batch["summary"]["total_fees_setl"])
        migrator = CheckpointedMigrator()
        for offset in range(0, 2000, 250):
            migrator.add_chunk(records[offset:offset + 250])
        final = migrator.finalize()
        self.assertEqual(final["summary"], batch["summary"])
        self.assertEqual(final["balances"], batch["balances"])
        self.assertEqual(final["checkpoint"]["chunks"], 8)

    def test_duplicate_conflict_on_block_change(self):
        first = record()
        moved = dict(first, block_number=1011)
        result = migrate_batch([first, moved])
        self.assertEqual(reasons(result), ["duplicate_conflict"])

    def test_fee_bps_upper_boundary(self):
        result = migrate_batch([record()], {"fee_bps": 1000})
        self.assertEqual(result["settlements"][0]["fee_setl"], 1000000)
        self.assertEqual(result["settlements"][0]["net_setl"], 9000000)

    def test_mixed_case_addresses_share_nonce_and_balance(self):
        result = migrate_batch([
            record(sender="0x" + "A" * 40, recipient="0x" + "B" * 40,
                   nonce=0, tx_index=0),
            record(sender=ALICE, recipient=BOB, nonce=1, tx_index=1),
        ])
        self.assertEqual(result["summary"]["settled_count"], 2)
        self.assertEqual(result["balances"][ALICE], -20000000)
        self.assertEqual(result["balances"][BOB], 19950000)

    def test_genesis_state_hash_for_empty_chunk(self):
        migrator = CheckpointedMigrator()
        checkpoint = migrator.add_chunk([])
        genesis = hashlib.sha256(b"chain-sandbox-genesis").hexdigest()
        expected = hashlib.sha256((genesis + "[]").encode()).hexdigest()
        self.assertEqual(checkpoint["state_hash"], expected)
        self.assertEqual(checkpoint["processed_total"], 0)

    def test_resume_after_pending_keeps_gap(self):
        migrator = CheckpointedMigrator()
        migrator.add_chunk([record(nonce=0, confirmations=1)])
        resumed = CheckpointedMigrator.from_state(
            json.loads(json.dumps(migrator.export_state())))
        resumed.add_chunk([record(nonce=1, block_number=1011)])
        final = resumed.finalize()
        self.assertEqual(final["summary"]["pending_count"], 1)
        self.assertEqual(reasons(final), ["nonce_gap"])

    def test_reconcile_extra_expected_address(self):
        result = migrate_batch([record()])
        verdict = reconcile(
            {ALICE: -10000000, BOB: 9975000, VAULT: 25000, CAROL: 5},
            result)
        self.assertFalse(verdict["ok"])
        self.assertEqual(verdict["mismatches"],
                         [{"address": CAROL, "expected": 5, "actual": 0}])

    def test_orphaned_duplicate_of_pending_still_ignored(self):
        pending = record(confirmations=2)
        orphan = dict(pending, status="orphaned")
        result = migrate_batch([pending, orphan])
        self.assertEqual(result["summary"]["pending_count"], 1)
        self.assertEqual(result["summary"]["orphaned_count"], 1)
        self.assertEqual(result["summary"]["duplicate_count"], 0)


class SeedSnapshotTests(unittest.TestCase):
    def test_seed_snapshot_shape(self):
        records, config = build_snapshot()
        result = migrate_batch(records, config)
        summary = result["summary"]
        self.assertEqual(summary["input_count"], len(records))
        self.assertEqual(summary["settled_count"], 6)
        self.assertEqual(summary["pending_count"], 1)
        self.assertEqual(summary["duplicate_count"], 1)
        self.assertEqual(summary["orphaned_count"], 1)
        self.assertEqual(summary["rejected_count"], 2)
        self.assertEqual(sum(result["balances"].values()), 0)
        self.assertEqual(reasons(result),
                         ["frozen_account", "denom_retired"])

    def test_seed_snapshot_deterministic(self):
        records, config = build_snapshot()
        again, _ = build_snapshot()
        self.assertEqual(records, again)
        self.assertEqual(migrate_batch(records, config)["summary"],
                         migrate_batch(again, config)["summary"])


class ExporterAndCliTests(unittest.TestCase):
    def test_settlements_csv_shape(self):
        result = migrate_batch([record(), record(nonce=1, tx_index=1)])
        text = settlements_csv(result)
        lines = text.splitlines()
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("tx_hash,log_index,block_number"))
        self.assertIn(",25000,9975000,", lines[1])

    def test_rejected_csv_and_summary_markdown(self):
        result = migrate_batch([record(nonce=4)])
        self.assertEqual(rejected_csv(result).splitlines(),
                         ["tx_hash,log_index,reason",
                          f"{result['rejected'][0]['tx_hash']},0,nonce_gap"])
        markdown = summary_markdown(result)
        self.assertIn("| rejected_count | 1 |", markdown)
        self.assertIn("| merkle_root |", markdown)
        positions = [markdown.index(f"| {key} |") for key in (
            "input_count", "settled_count", "rejected_count",
            "total_gross_setl", "merkle_root")]
        self.assertEqual(positions, sorted(positions))
        self.assertTrue(markdown.endswith("\n"))

    def _write_input(self, folder, payload):
        path = Path(folder) / "input.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_cli_batch_and_exports(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            source = self._write_input(
                folder, {"records": [record()], "config": {"fee_bps": 25}})
            target = Path(folder) / "result.json"
            code = cli_main([str(source), str(target),
                             "--csv-dir", str(Path(folder) / "out")])
            self.assertEqual(code, 0)
            result = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(result["summary"]["settled_count"], 1)
            self.assertEqual(len(result["settlements"]), 1)
            self.assertTrue((Path(folder) / "out" / "settlements.csv").is_file())
            self.assertTrue((Path(folder) / "out" / "rejected.csv").is_file())
            self.assertIn("settled_count",
                          (Path(folder) / "out" / "summary.md").read_text())

    def test_cli_chunked_matches_batch_summary(self):
        import tempfile
        records = [record(nonce=i, tx_index=i) for i in range(5)]
        with tempfile.TemporaryDirectory() as folder:
            source = self._write_input(folder, records)
            target = Path(folder) / "result.json"
            code = cli_main([str(source), str(target), "--chunk-size", "2"])
            self.assertEqual(code, 0)
            result = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(result["checkpoint"]["chunks"], 3)
            self.assertEqual(result["summary"],
                             migrate_batch(records)["summary"])

    def test_cli_rejects_bad_input(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "result.json"
            missing = Path(folder) / "missing.json"
            self.assertEqual(cli_main([str(missing), str(target)]), 2)
            broken = Path(folder) / "broken.json"
            broken.write_text("{not json", encoding="utf-8")
            self.assertEqual(cli_main([str(broken), str(target)]), 2)
            wrong = self._write_input(folder, {"nope": []})
            self.assertEqual(cli_main([str(wrong), str(target)]), 2)
            good = self._write_input(folder, [record()])
            self.assertEqual(
                cli_main([str(good), str(target), "--chunk-size", "0"]), 2)
            self.assertFalse(target.exists())


class LargeSnapshotTests(unittest.TestCase):
    def test_large_snapshot_accounting(self):
        records, config = build_large_snapshot()
        result = migrate_batch(records, config)
        summary = result["summary"]
        self.assertEqual(summary["input_count"], 621)
        self.assertEqual(summary["settled_count"], 600)
        self.assertEqual(summary["duplicate_count"], 10)
        self.assertEqual(summary["orphaned_count"], 6)
        self.assertEqual(summary["pending_count"], 5)
        self.assertEqual(summary["rejected_count"], 0)
        self.assertEqual(sum(result["balances"].values()), 0)

    def test_large_snapshot_chunked_equivalence(self):
        records, config = build_large_snapshot()
        migrator = CheckpointedMigrator(config)
        for offset in range(0, len(records), 100):
            migrator.add_chunk(records[offset:offset + 100])
        self.assertEqual(migrator.finalize()["summary"],
                         migrate_batch(records, config)["summary"])


if __name__ == "__main__":
    unittest.main()
