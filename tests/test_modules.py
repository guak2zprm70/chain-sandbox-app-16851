"""Module level checks for operations infrastructure and wiring."""

import hashlib
import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "environment"))

from app import addresses, amounts, audit_trail, cache_store, checkpoint
from app import config, dedupe, errors, exporter, fees, health
from app import http_service, ledger, main as app_main, merkle, metrics
from app import nonce, persistence, reconciliation, reporting, runtime
from app import seed_chain, serialization, validation

ALICE = "0x" + "a" * 40
BOB = "0x" + "b" * 40


def sample_record(**overrides):
    record = {
        "tx_hash": "0x" + "3" * 64,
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
    record.update(overrides)
    return record


class InfrastructureTests(unittest.TestCase):
    def test_memory_store_round_trip(self):
        store = persistence.MemoryStore()
        self.assertTrue(store.ping())
        result = {
            "settlements": [{"tx_hash": "0x" + "3" * 64}],
            "balances": {ALICE: -5, BOB: 5},
            "summary": {"settled_count": 1, "merkle_root": "abc"},
        }
        receipt = store.save_result(result)
        self.assertEqual(receipt["backend"], "memory")
        self.assertEqual(receipt["settlements_written"], 1)
        self.assertEqual(store.counts(),
                         {"settlements": 1, "balances": 2, "runs": 1})
        self.assertEqual(store.describe()["backend"], "memory")

    def test_memory_cache_operations(self):
        cache = cache_store.MemoryCache()
        self.assertTrue(cache.ping())
        cache.setex("k", 60, "v")
        self.assertEqual(cache.get("k"), "v")
        self.assertGreater(cache.ttl("k"), 0)
        self.assertEqual(cache.sadd("s", "a", "b", "a"), 2)
        self.assertEqual(cache.smembers("s"), ["a", "b"])
        self.assertEqual(cache.delete("k"), 1)
        self.assertIsNone(cache.get("k"))
        receipt = cache.cache_result({
            "settlements": [{"tx_hash": "0x" + "3" * 64}],
            "summary": {"settled_count": 1, "merkle_root": "abc"},
        })
        self.assertEqual(receipt["settled_added"], 1)
        self.assertEqual(cache.latest_summary()["merkle_root"], "abc")

    def test_runtime_settings_from_env(self):
        settings = runtime.settings_from_env({
            "PGHOST": "db", "PGPORT": "5433", "REDIS_HOST": "cache",
            "REQUIRE_LIVE_INFRA": "1", "API_PORT": "9000",
        })
        self.assertTrue(settings.live_database)
        self.assertTrue(settings.live_cache)
        self.assertTrue(settings.require_live_infra)
        self.assertEqual(settings.pg_port, 5433)
        self.assertEqual(settings.api_port, 9000)
        self.assertNotIn("pg_password", settings.describe())
        empty = runtime.settings_from_env({})
        self.assertFalse(empty.live_database)
        self.assertFalse(runtime.live_infra_required({}))

    def test_health_with_memory_backends(self):
        document = health.check_health(
            runtime.settings_from_env({}),
            persistence.MemoryStore(), cache_store.MemoryCache())
        self.assertTrue(document["ok"])
        self.assertEqual(document["database"]["backend"], "memory")
        self.assertEqual(health.health_status_code(document), 200)
        self.assertEqual(health.health_status_code({"ok": False}), 503)

    def test_open_store_and_cache_defaults(self):
        settings = runtime.settings_from_env({})
        self.assertEqual(persistence.open_store(settings).backend, "memory")
        self.assertEqual(cache_store.open_cache(settings).backend, "memory")
        live = runtime.settings_from_env(
            {"PGHOST": "db", "REDIS_HOST": "cache"})
        self.assertEqual(persistence.open_store(live).backend, "postgres")
        self.assertEqual(cache_store.open_cache(live).backend, "redis")


class HelperModuleTests(unittest.TestCase):
    def test_amount_rendering(self):
        self.assertEqual(amounts.format_minor(12345678), "12.345678")
        self.assertEqual(amounts.format_minor(-1), "-0.000001")
        self.assertEqual(amounts.format_signed_minor(5), "+0.000005")
        self.assertEqual(amounts.amount_band(0), "zero")
        self.assertEqual(amounts.split_whole_fraction(12345678),
                         (12, 345678))
        self.assertEqual(amounts.sum_minor([1, 2, 3]), 6)
        self.assertEqual(amounts.clamp_minor(10, 5), 5)
        self.assertEqual(amounts.total_by_band([0, 5])["zero"], 1)
        self.assertEqual(amounts.describe_amount(1000000)["decimal"],
                         "1.000000")

    def test_address_helpers(self):
        self.assertTrue(addresses.is_zero_address("0x" + "0" * 40))
        self.assertTrue(addresses.same_account(ALICE, "0x" + "A" * 40))
        self.assertIn("...", addresses.short_address(ALICE))
        self.assertEqual(len(addresses.address_fingerprint(ALICE)), 16)
        self.assertEqual(addresses.sort_addresses([BOB, ALICE]),
                         [ALICE, BOB])
        self.assertFalse(addresses.describe_address(ALICE)["is_zero"])

    def test_config_helpers(self):
        cfg = config.resolve_config({"fee_bps": 50})
        self.assertEqual(cfg["fee_bps"], 50)
        self.assertEqual(cfg["upgrade_block"], 1000)
        self.assertEqual(config.describe_config(cfg)["fee_bps"], 50)
        self.assertEqual(len(config.config_fingerprint(cfg)), 64)
        self.assertEqual(config.frozen_set(
            {"frozen_addresses": ["0x" + "A" * 40]}), {ALICE})
        self.assertEqual(config.starting_nonce_table(
            {"starting_nonces": {ALICE: 3}}), {ALICE: 3})
        self.assertEqual(config.unknown_config_keys({"nope": 1}), ["nope"])
        self.assertEqual(config.known_config_keys({"fee_bps": 1}),
                         ["fee_bps"])

    def test_validation_helpers(self):
        record = sample_record()
        self.assertTrue(validation.shape_ok(record))
        self.assertEqual(validation.missing_fields({"a": 1}),
                         list(validation.RECORD_FIELDS))
        self.assertFalse(validation.is_non_negative_int(True))
        self.assertTrue(validation.status_known(record))
        self.assertTrue(validation.denom_known(record))
        ordered = validation.canonical_order(
            [sample_record(block_number=1011), record])
        self.assertEqual(ordered[0]["block_number"], 1010)
        self.assertEqual(validation.record_identity(record),
                         (record["tx_hash"], 0))
        self.assertTrue(validation.describe_record(record)["shape_ok"])

    def test_fee_and_merkle_helpers(self):
        self.assertTrue(fees.conversion_identity_holds(5, 4, 0))
        self.assertTrue(fees.fee_identity_holds(100, 25, 75))
        self.assertEqual(fees.net_for_gross(100, 25), 75)
        self.assertEqual(fees.effective_rate_bps(25, 10000), 25)
        entry = {"tx_hash": "0x" + "3" * 64, "log_index": 0,
                 "sender": ALICE, "recipient": BOB, "net_setl": 75,
                 "fee_setl": 25, "nonce": 0}
        entry["leaf"] = merkle.settlement_leaf(entry)
        self.assertTrue(merkle.verify_leaf(entry))
        self.assertTrue(merkle.verify_all_leaves([entry]))
        self.assertEqual(merkle.leaf_count([entry]), 1)
        self.assertEqual(
            merkle.describe_commitment([entry])["leaf_count"], 1)

    def test_ledger_dedupe_nonce_helpers(self):
        book = ledger.BalanceBook({ALICE: -10, BOB: 10})
        self.assertEqual(book.total(), 0)
        self.assertEqual(book.balance_of(ALICE), -10)
        self.assertEqual(book.describe()["accounts"], 2)
        self.assertEqual(ledger.balance_total({ALICE: 1, BOB: -1}), 0)
        self.assertEqual(ledger.top_accounts({ALICE: -10})[0]["address"],
                         ALICE)
        slots = dedupe.SeenSlots()
        record = sample_record()
        self.assertEqual(slots.claim(record), "new")
        self.assertTrue(slots.seen(record))
        restored = dedupe.SeenSlots(slots.snapshot())
        self.assertTrue(restored.seen(record))
        self.assertEqual(slots.describe()["claimed_slots"], 1)
        tracker = nonce.NonceTracker({ALICE: 2})
        self.assertEqual(tracker.expected(ALICE), 2)
        self.assertEqual(nonce.sequence_gaps([0, 1, 3]), [2])
        self.assertTrue(nonce.is_sequential([0, 1, 2]))
        self.assertEqual(tracker.describe()["tracked_senders"], 1)

    def test_checkpoint_serialization_errors(self):
        genesis = hashlib.sha256(b"chain-sandbox-genesis").hexdigest()
        self.assertEqual(checkpoint.GENESIS_STATE_HASH, genesis)
        expected = hashlib.sha256((genesis + "[]").encode()).hexdigest()
        self.assertEqual(checkpoint.next_state_hash(genesis, []), expected)
        sealed = checkpoint.seal_state({"chunk_index": 1})
        self.assertIn("checksum", sealed)
        self.assertEqual(serialization.json_round_trip({"a": 1}),
                         {"a": 1})
        self.assertTrue(serialization.is_json_safe({"a": [1]}))
        self.assertEqual(serialization.load_json_text('{"a": 1}'),
                         {"a": 1})
        with self.assertRaises(ValueError):
            serialization.load_json_text("{nope")
        self.assertTrue(errors.known_reason("nonce_gap"))
        self.assertEqual(errors.reason_index("nonce_gap"), 12)
        self.assertEqual(errors.error_payload(
            errors.ConfigError("x"))["error"], "invalid_config")

    def test_metrics_audit_reporting(self):
        counter = metrics.Counter()
        counter.increment("runs")
        self.assertEqual(counter.value("runs"), 1)
        trail = audit_trail.AuditTrail()
        trail.append("started", {"n": 1})
        trail.append("finished", {"n": 2})
        self.assertTrue(trail.verify())
        self.assertEqual(trail.describe()["events"], 2)
        result = {
            "settlements": [],
            "pending": [],
            "rejected": [{"tx_hash": "x", "log_index": 0,
                          "reason": "nonce_gap"}],
            "balances": {ALICE: -10, BOB: 10},
            "summary": {"input_count": 1, "settled_count": 0,
                        "pending_count": 0, "rejected_count": 1,
                        "duplicate_count": 0, "orphaned_count": 0,
                        "total_gross_setl": 0, "total_net_setl": 0,
                        "total_fees_setl": 0, "total_dust_fifths": 0,
                        "merkle_root": "abc"},
        }
        report = reporting.report_dict(result)
        self.assertEqual(report["balance_total"], 0)
        self.assertIn("nonce_gap: 1", reporting.rejection_lines(result))
        self.assertIn("Settlement migration report",
                      reporting.render_report(result))
        self.assertEqual(metrics.bucket_shares(
            result["summary"])["rejected_count"], 100.0)
        self.assertEqual(
            reconciliation.expectation_total({ALICE: -10, BOB: 10}), 0)
        self.assertEqual(
            reconciliation.normalize_expectation(
                {"0x" + "A" * 40: 1}), {ALICE: 1})

    def test_seed_and_exporter_helpers(self):
        described = seed_chain.describe_snapshot()
        self.assertEqual(described["seed"], 16851)
        self.assertGreater(described["record_count"], 10)
        self.assertEqual(
            seed_chain.describe_large_snapshot(24)["sender_count"], 12)
        bundle = exporter.export_bundle({
            "settlements": [], "rejected": [],
            "summary": {key: 0 for key in exporter.SUMMARY_KEYS}})
        self.assertEqual(sorted(bundle),
                         ["rejected.csv", "settlements.csv", "summary.md"])


class WiringTests(unittest.TestCase):
    def test_operations_report_covers_modules(self):
        report = app_main.operations_report(
            runtime.settings_from_env({}))
        for key in ("summary", "health", "audit", "merkle", "ledger",
                    "slots", "nonces", "checkpoint", "serialization",
                    "fee_split", "address_sample", "http_handler"):
            self.assertIn(key, report)
        self.assertTrue(report["health"]["ok"])
        self.assertTrue(report["audit"]["chain_valid"])
        self.assertEqual(report["cli_parser"], "chain-migrate")

    def test_http_service_end_to_end(self):
        settings = runtime.settings_from_env({})
        store = persistence.MemoryStore()
        cache = cache_store.MemoryCache()

        def callback(records, config_value):
            return app_main.migrate_and_store(
                records, config_value, settings, store, cache)

        server = http_service.build_server(
            "127.0.0.1", 0, callback, settings, store, cache)
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_address[1]}"
            with urllib.request.urlopen(base + "/health",
                                        timeout=5) as response:
                health_doc = json.loads(response.read().decode("utf-8"))
            self.assertTrue(health_doc["ok"])
            request = urllib.request.Request(
                base + "/migrate",
                data=json.dumps({"records": [sample_record()]}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST")
            with urllib.request.urlopen(request, timeout=5) as response:
                result = json.loads(response.read().decode("utf-8"))
            self.assertEqual(result["summary"]["settled_count"], 1)
            self.assertEqual(result["summary"]["total_fees_setl"], 25000)
            self.assertEqual(result["summary"]["total_net_setl"], 9975000)
            self.assertEqual(result["persistence"]["backend"], "memory")
            self.assertEqual(result["cache"]["backend"], "memory")
            self.assertEqual(store.counts()["settlements"], 1)
            self.assertEqual(cache.latest_summary()["settled_count"], 1)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
