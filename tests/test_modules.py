"""Documented public contract and infrastructure wiring checks.

Only behaviour promised in instruction.md is asserted here: the
settlement public API, the CLI and exporter entry points, the
seeded large snapshot, and the real PostgreSQL, Redis and HTTP
service wiring. Internal helper modules, private function names,
and undocumented return shapes are deliberately not bound, so a
solver may refactor them freely.
"""

import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "environment" / "app"
sys.path.insert(0, str(ROOT / "environment"))

from app import cli, exporter, seed_chain, settlement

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


class PublicApiTests(unittest.TestCase):
    def test_documented_settlement_entry_points(self):
        self.assertEqual(settlement.parse_amount("1.500000"), 1500000)
        self.assertEqual(settlement.normalize_address(ALICE.upper()
                         .replace("0X", "0x")), ALICE)
        self.assertEqual(
            settlement.normalize_tx_hash("0x" + "C" * 64),
            "0x" + "c" * 64)
        result = settlement.migrate_batch([sample_record()])
        self.assertEqual(
            sorted(result),
            ["balances", "pending", "rejected", "settlements",
             "summary"])
        self.assertEqual(result["summary"]["settled_count"], 1)
        self.assertEqual(settlement.compute_merkle_root([]),
                         hashlib.sha256(b"").hexdigest())
        verdict = settlement.reconcile(result["balances"], result)
        self.assertTrue(verdict["ok"])
        self.assertEqual(verdict["mismatches"], [])

    def test_documented_checkpointed_migrator(self):
        records = [sample_record(),
                   sample_record(tx_hash="0x" + "4" * 64, nonce=1,
                                 block_number=1011)]
        migrator = settlement.CheckpointedMigrator()
        report = migrator.add_chunk(records[:1])
        self.assertEqual(report["chunk_index"], 1)
        state = migrator.export_state()
        resumed = settlement.CheckpointedMigrator.from_state(
            json.loads(json.dumps(state)))
        resumed.add_chunk(records[1:])
        final = resumed.finalize()
        batch = settlement.migrate_batch(records)
        self.assertEqual(final["settlements"], batch["settlements"])
        self.assertEqual(final["balances"], batch["balances"])
        self.assertEqual(final["summary"], batch["summary"])
        self.assertIn("checkpoint", final)

    def test_documented_cli_and_exporter(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "input.json"
            output = Path(tmp) / "output.json"
            csv_dir = Path(tmp) / "csv"
            source.write_text(json.dumps([sample_record()]),
                              encoding="utf-8")
            code = cli.main([str(source), str(output),
                             "--csv-dir", str(csv_dir)])
            self.assertEqual(code, 0)
            result = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["summary"]["settled_count"], 1)
            for name in ("settlements.csv", "rejected.csv",
                         "summary.md"):
                self.assertTrue((csv_dir / name).is_file(), name)
        self.assertTrue(
            exporter.settlements_csv(result).endswith("\n"))
        self.assertTrue(exporter.rejected_csv(result).endswith("\n"))
        self.assertIn("settled_count",
                      exporter.summary_markdown(result))

    def test_documented_large_snapshot_accounting(self):
        records, config = seed_chain.build_large_snapshot(120)
        result = settlement.migrate_batch(records, config)
        summary = result["summary"]
        accounted = (summary["settled_count"]
                     + summary["pending_count"]
                     + summary["rejected_count"]
                     + summary["duplicate_count"]
                     + summary["orphaned_count"])
        self.assertEqual(accounted, summary["input_count"])
        self.assertEqual(sum(result["balances"].values()), 0)


class InfrastructureWiringTests(unittest.TestCase):
    def test_real_driver_and_server_wiring_present(self):
        joined = "\n".join(
            path.read_text(encoding="utf-8")
            for path in sorted(APP.glob("*.py")))
        self.assertIn("pg8000", joined)
        self.assertIn("redis", joined)
        self.assertIn("ThreadingHTTPServer", joined)
        self.assertIn("SELECT 1", joined)
        # Real connections are cleaned up in finally blocks.
        self.assertIn("finally:", joined)
        self.assertIn(".close()", joined)

    def test_http_service_end_to_end(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        env = dict(os.environ)
        env["API_HOST"] = "127.0.0.1"
        env["API_PORT"] = str(port)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        process = subprocess.Popen(
            [sys.executable, "-B", "-m", "app.main"],
            cwd=str(ROOT / "environment"), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}"
        try:
            deadline = time.time() + 15
            health_doc = None
            while time.time() < deadline:
                if process.poll() is not None:
                    self.fail("api process exited during startup")
                try:
                    with urllib.request.urlopen(
                            base + "/health", timeout=2) as response:
                        health_doc = json.loads(
                            response.read().decode("utf-8"))
                    break
                except OSError:
                    time.sleep(0.1)
            self.assertIsNotNone(health_doc)
            self.assertTrue(health_doc["ok"])
            request = urllib.request.Request(
                base + "/migrate",
                data=json.dumps(
                    {"records": [sample_record()]}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST")
            with urllib.request.urlopen(request, timeout=5) as response:
                result = json.loads(response.read().decode("utf-8"))
            self.assertEqual(result["summary"]["settled_count"], 1)
            self.assertIn("persistence", result)
            self.assertIn("cache", result)
            with urllib.request.urlopen(base + "/summary",
                                        timeout=5) as response:
                document = json.loads(response.read().decode("utf-8"))
            summary = document.get("summary", document)
            self.assertEqual(summary["settled_count"], 1)
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
