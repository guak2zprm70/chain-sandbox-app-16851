"""Live integration checks against real Postgres, Redis and HTTP.

These tests run when REQUIRE_LIVE_INFRA=1 or PGHOST is present, which
is the case inside the compose verify service. They talk to the
backing services directly with the native pg8000 and redis drivers
and with urllib over TCP, independent of the application modules.
"""

import hashlib
import json
import os
import sys
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "environment"))

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))
API_BASE = os.environ.get("API_BASE_URL", "http://api:8080").rstrip("/")
ALICE = "0x" + "a" * 40
BOB = "0x" + "b" * 40
VAULT = "0x" + "0" * 38 + "fe"
TX_LEG = "0x" + "1" * 64
TX_SETL = "0x" + "2" * 64


def record(tx_hash, block, denom, nonce):
    return {
        "tx_hash": tx_hash,
        "log_index": 0,
        "block_number": block,
        "tx_index": 0,
        "sender": ALICE,
        "recipient": BOB,
        "amount": "10.000000",
        "denom": denom,
        "nonce": nonce,
        "confirmations": 20,
        "status": "canonical",
    }


def leaf(tx_hash, net, fee, nonce):
    line = ":".join([tx_hash, "0", ALICE, BOB, str(net), str(fee),
                     str(nonce)])
    return hashlib.sha256(line.encode("utf-8")).hexdigest()


@unittest.skipUnless(LIVE, "live infrastructure not configured")
class LiveIntegrationTests(unittest.TestCase):
    def pg_connect(self):
        import pg8000.dbapi

        return pg8000.dbapi.connect(
            host=os.environ["PGHOST"],
            port=int(os.environ.get("PGPORT", "5432")),
            database=os.environ.get("PGDATABASE", "chain_lab"),
            user=os.environ.get("PGUSER", "chain"),
            password=os.environ.get("PGPASSWORD", ""),
        )

    def redis_client(self):
        import redis

        return redis.Redis(
            host=os.environ["REDIS_HOST"],
            port=int(os.environ.get("REDIS_PORT", "6379")),
            socket_connect_timeout=5,
            socket_timeout=5,
            decode_responses=True,
        )

    def http_json(self, path, payload=None):
        if payload is None:
            with urllib.request.urlopen(API_BASE + path,
                                        timeout=10) as response:
                return response.status, json.loads(
                    response.read().decode("utf-8"))
        request = urllib.request.Request(
            API_BASE + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(
                response.read().decode("utf-8"))

    def test_health_reports_live_backends(self):
        status, health = self.http_json("/health")
        self.assertEqual(status, 200)
        self.assertTrue(health["ok"])
        self.assertEqual(health["database"]["backend"], "postgres")
        self.assertTrue(health["database"]["ok"])
        self.assertEqual(health["cache"]["backend"], "redis")
        self.assertTrue(health["cache"]["ok"])
        self.assertTrue(health["live_database"])
        self.assertTrue(health["live_cache"])

    def test_migrate_persists_and_caches_exact_values(self):
        cache = self.redis_client()
        try:
            commands_before = cache.info("stats")[
                "total_commands_processed"]
        finally:
            cache.close()

        status, result = self.http_json("/migrate", {
            "records": [
                record(TX_LEG, 990, "LEG", 0),
                record(TX_SETL, 1010, "SETL", 1),
            ],
            "config": {"fee_bps": 25},
        })
        self.assertEqual(status, 200)
        summary = result["summary"]
        self.assertEqual(summary["input_count"], 2)
        self.assertEqual(summary["settled_count"], 2)
        self.assertEqual(summary["pending_count"], 0)
        self.assertEqual(summary["rejected_count"], 0)
        self.assertEqual(summary["total_gross_setl"], 18000000)
        self.assertEqual(summary["total_fees_setl"], 45000)
        self.assertEqual(summary["total_net_setl"], 17955000)
        self.assertEqual(result["balances"][ALICE], -18000000)
        self.assertEqual(result["balances"][BOB], 17955000)
        self.assertEqual(result["balances"][VAULT], 45000)
        self.assertEqual(sum(result["balances"].values()), 0)
        expected_leaves = [
            leaf(TX_LEG, 7980000, 20000, 0),
            leaf(TX_SETL, 9975000, 25000, 1),
        ]
        expected_root = hashlib.sha256(
            bytes.fromhex(expected_leaves[0])
            + bytes.fromhex(expected_leaves[1])).hexdigest()
        self.assertEqual(summary["merkle_root"], expected_root)
        self.assertEqual(result["persistence"]["backend"], "postgres")
        self.assertEqual(result["cache"]["backend"], "redis")
        run_id = result["persistence"]["run_id"]

        connection = self.pg_connect()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "SELECT gross_setl, fee_setl, net_setl, leaf "
                    "FROM settlements WHERE tx_hash = %s", (TX_LEG,))
                row = cursor.fetchone()
                self.assertIsNotNone(row)
                self.assertEqual(tuple(row[:3]), (8000000, 20000, 7980000))
                self.assertEqual(row[3], expected_leaves[0])
                cursor.execute(
                    "SELECT COUNT(*) FROM settlements "
                    "WHERE tx_hash IN (%s, %s)", (TX_LEG, TX_SETL))
                self.assertEqual(cursor.fetchone()[0], 2)
                cursor.execute(
                    "SELECT COALESCE(SUM(delta_setl), 0), COUNT(*) "
                    "FROM balance_deltas WHERE run_id = %s", (run_id,))
                total, count = cursor.fetchone()
                self.assertEqual(total, 0)
                self.assertEqual(count, 3)
                cursor.execute(
                    "SELECT settled_count, merkle_root "
                    "FROM migration_runs WHERE run_id = %s", (run_id,))
                run_row = cursor.fetchone()
                self.assertEqual(run_row[0], 2)
                self.assertEqual(run_row[1], expected_root)
                cursor.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'settlements'")
                columns = {row[0] for row in cursor.fetchall()}
                self.assertTrue(
                    {"tx_hash", "gross_setl", "fee_setl", "net_setl",
                     "leaf"} <= columns)
            finally:
                cursor.close()
        finally:
            connection.close()

        cache = self.redis_client()
        try:
            cached = json.loads(cache.get("chain:latest_summary"))
            self.assertEqual(cached["merkle_root"], expected_root)
            self.assertEqual(cached["settled_count"], 2)
            self.assertEqual(cache.get("chain:latest_merkle_root"),
                             expected_root)
            self.assertGreater(cache.ttl("chain:latest_summary"), 0)
            self.assertTrue(cache.sismember("chain:settled_tx_hashes",
                                            TX_LEG))
            self.assertTrue(cache.sismember("chain:settled_tx_hashes",
                                            TX_SETL))
            commands_after = cache.info("stats")[
                "total_commands_processed"]
            self.assertGreater(commands_after, commands_before)
        finally:
            cache.close()

        status, summary_doc = self.http_json("/summary")
        self.assertEqual(status, 200)
        self.assertEqual(summary_doc["summary"]["merkle_root"],
                         expected_root)


if __name__ == "__main__":
    unittest.main()
