#!/usr/bin/env python3
"""Semantic mutation testing against the reference implementation.

Each mutant is a single edit to a clean reference copy. A mutant is
killed when the behavior suite fails on it. Results land in
eval_logs/mutation_report.json. Nothing here is hand scored.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = "environment/app/settlement.py"

MUTANTS = [
    ("fee_divisor", 'gross * self.cfg["fee_bps"] // 10000',
     'gross * self.cfg["fee_bps"] // 1000'),
    ("conversion_rate", "amount_minor * 4 // 5", "amount_minor * 5 // 4"),
    ("dust_zeroed", "dust_fifths = amount_minor * 4 - gross * 5",
     "dust_fifths = 0"),
    ("finality_strict",
     'record["confirmations"] < self.cfg["finality_depth"]',
     'record["confirmations"] <= self.cfg["finality_depth"]'),
    ("orphaned_settles", 'if record["status"] == "orphaned":',
     'if False and record["status"] == "orphaned":'),
    ("dedupe_off", "if key in self.seen:", "if False and key in self.seen:"),
    ("conflict_as_duplicate", 'self._reject(record, "duplicate_conflict")',
     "self.duplicate_count += 1"),
    ("frozen_off", "if sender in self.frozen or recipient in self.frozen:",
     "if False and (sender in self.frozen or recipient in self.frozen):"),
    ("self_transfer_off", "if sender == recipient:",
     "if False and sender == recipient:"),
    ("zero_address_off",
     "if sender == ZERO_ADDRESS or recipient == ZERO_ADDRESS:",
     "if False and (sender == ZERO_ADDRESS or recipient == ZERO_ADDRESS):"),
    ("amount_decimals", "{1,6}", "{1,9}"),
    ("amount_scale", "MINOR_PER_UNIT = 1000000", "MINOR_PER_UNIT = 100000"),
    ("nonce_gap_off", 'if record["nonce"] > expected:',
     'if False and record["nonce"] > expected:'),
    ("nonce_replay_off", 'if record["nonce"] < expected:',
     'if False and record["nonce"] < expected:'),
    ("denom_retired_off", 'if record["denom"] == "LEG" and not pre_upgrade:',
     'if False and record["denom"] == "LEG" and not pre_upgrade:'),
    ("denom_not_active_off",
     'if record["denom"] == "SETL" and pre_upgrade:',
     'if False and record["denom"] == "SETL" and pre_upgrade:'),
    ("sender_balance_sign", "self._credit(sender, -gross)",
     "self._credit(sender, gross)"),
    ("fee_vault_credit", 'self._credit(self.cfg["fee_vault"], fee)',
     'self._credit(self.cfg["fee_vault"], 0)'),
    ("net_ignores_fee", "net = gross - fee", "net = gross"),
    ("merkle_odd_leaf",
     "right = level[i + 1] if i + 1 < len(level) else left",
     "right = level[i + 1] if i + 1 < len(level) else b''"),
    ("merkle_empty_root", 'return hashlib.sha256(b"").hexdigest()',
     'return hashlib.sha256(b"x").hexdigest()'),
    ("ordering_reversed", "sorted(records, key=_sort_key)",
     "sorted(records, key=_sort_key, reverse=True)"),
    ("pending_consumes_nonce", "self.pending.append({",
     "self.next_nonce[sender] = self.next_nonce.get(sender, 0) + 1\n"
     "            self.pending.append({"),
    ("state_checksum_off", 'if digest != state["checksum"]:',
     'if False and digest != state["checksum"]:'),
    ("reconcile_always_ok",
     'return {"ok": not mismatches, "mismatches": mismatches}',
     'return {"ok": True, "mismatches": mismatches}'),
    ("amount_cap_off", 'if amount_minor > self.cfg["max_amount_minor"]:',
     'if False and amount_minor > self.cfg["max_amount_minor"]:'),
    ("address_length", "[0-9a-fA-F]{40}", "[0-9a-fA-F]{39,40}"),
    ("summary_fee_total",
     '"total_fees_setl": sum(e["fee_setl"] for e in self.settlements)',
     '"total_fees_setl": sum(e["net_setl"] for e in self.settlements)'),
    ("fee_bps_cap", 'cfg["fee_bps"] > 1000', 'cfg["fee_bps"] > 10000'),
    ("leaf_field_order",
     'str(entry["net_setl"]),\n        str(entry["fee_setl"]),',
     'str(entry["fee_setl"]),\n        str(entry["net_setl"]),'),
    ("genesis_hash", 'hashlib.sha256(b"chain-sandbox-genesis")',
     'hashlib.sha256(b"chain-sandbox-other")'),
    ("fingerprint_block",
     'record["nonce"], record["block_number"])',
     'record["nonce"], 0)'),
]


def fresh_reference_copy(base):
    work = Path(tempfile.mkdtemp(dir=base))
    shutil.copytree(
        ROOT, work, dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
    subprocess.run(
        [sys.executable, str(ROOT / "solution" / "apply_patch.py"),
         str(work), str(work / "solution" / "reference.patch")],
        check=True, capture_output=True)
    return work


def main():
    started = time.time()
    results = []
    with tempfile.TemporaryDirectory() as base:
        for name, old, new in MUTANTS:
            work = fresh_reference_copy(base)
            target = work / TARGET
            text = target.read_text(encoding="utf-8")
            if text.count(old) != 1:
                results.append({"mutant": name, "file": TARGET,
                                "status": "anchor_error",
                                "anchor_count": text.count(old)})
                continue
            target.write_text(text.replace(old, new), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                cwd=work, capture_output=True, text=True, timeout=120)
            results.append({
                "mutant": name,
                "file": TARGET,
                "status": "killed" if run.returncode != 0 else "survived",
            })
            shutil.rmtree(work, ignore_errors=True)
    killed = sum(1 for item in results if item["status"] == "killed")
    report = {
        "total_mutants": len(results),
        "killed": killed,
        "survived": len(results) - killed,
        "kill_rate_percent": round(100.0 * killed / len(results), 2),
        "duration_seconds": round(time.time() - started, 3),
        "results": results,
    }
    out = ROOT / "eval_logs" / "mutation_report.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"mutants killed={killed}/{len(results)} "
          f"kill_rate={report['kill_rate_percent']}% "
          f"duration={report['duration_seconds']}s")
    return 0 if killed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
