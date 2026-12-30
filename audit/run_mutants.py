#!/usr/bin/env python3
"""Semantic mutation testing against the reference implementation.

Each mutant is a single edit to a clean reference copy. A mutant is
killed when the test suite fails on it. Results land in
audit/mutation_report.json unless --out-dir points elsewhere.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MUTANTS = [
    ("amount_fraction_digits", "environment/app/amounts.py",
     "{1,6}", "{1,9}"),
    ("amount_scale", "environment/app/amounts.py",
     "return int(whole) * MINOR_PER_UNIT + fraction",
     "return int(whole) * 100000 + fraction"),
    ("amount_leading_zeros", "environment/app/amounts.py",
     "(0|[1-9][0-9]*)", "[0-9]+"),
    ("address_length", "environment/app/addresses.py",
     "[0-9a-fA-F]{40}", "[0-9a-fA-F]{39,40}"),
    ("tx_hash_length", "environment/app/addresses.py",
     "[0-9a-fA-F]{64}", "[0-9a-fA-F]{63,64}"),
    ("fee_bps_cap", "environment/app/config.py",
     '_require_int(cfg, "fee_bps", 0, 1000)',
     '_require_int(cfg, "fee_bps", 0, 10000)'),
    ("amount_cap_floor", "environment/app/config.py",
     '_require_int(cfg, "max_amount_minor", 1)',
     '_require_int(cfg, "max_amount_minor", 0)'),
    ("conversion_rate", "environment/app/fees.py",
     "gross = amount_minor * LEG_NUMERATOR // LEG_DENOMINATOR",
     "gross = amount_minor * LEG_DENOMINATOR // LEG_NUMERATOR"),
    ("dust_zeroed", "environment/app/fees.py",
     "dust = amount_minor * LEG_NUMERATOR - gross * LEG_DENOMINATOR",
     "dust = 0"),
    ("fee_divisor", "environment/app/fees.py",
     "return int(gross_setl) * int(fee_bps) // BPS_DENOMINATOR",
     "return int(gross_setl) * int(fee_bps) // 1000"),
    ("summary_fee_total", "environment/app/fees.py",
     '"total_fees_setl": sum(e["fee_setl"] for e in settlements)',
     '"total_fees_setl": sum(e["net_setl"] for e in settlements)'),
    ("merkle_odd_leaf", "environment/app/merkle.py",
     "right = level[index + 1] if index + 1 < len(level) else left",
     "right = level[index + 1] if index + 1 < len(level) else b''"),
    ("merkle_empty_root", "environment/app/merkle.py",
     "        return EMPTY_ROOT",
     "        return hashlib.sha256(b'x').hexdigest()"),
    ("fee_vault_credit", "environment/app/ledger.py",
     'self.credit(fee_vault, entry["fee_setl"])',
     "self.credit(fee_vault, 0)"),
    ("sender_balance_sign", "environment/app/ledger.py",
     'self.credit(entry["sender"], -entry["gross_setl"])',
     'self.credit(entry["sender"], entry["gross_setl"])'),
    ("duplicate_as_new", "environment/app/dedupe.py",
     '            return "duplicate"', '            return "new"'),
    ("conflict_as_duplicate", "environment/app/dedupe.py",
     '        return "conflict"', '        return "duplicate"'),
    ("nonce_replay_label", "environment/app/nonce.py",
     '            return "replay"', '            return "gap"'),
    ("nonce_gap_label", "environment/app/nonce.py",
     '            return "gap"', '            return "replay"'),
    ("checkpoint_checksum_off", "environment/app/checkpoint.py",
     'return checksum_of(omit(state, ["checksum"])) == state["checksum"]',
     "return True"),
    ("reconcile_always_ok", "environment/app/reconciliation.py",
     'return {"ok": not mismatches, "mismatches": mismatches}',
     'return {"ok": True, "mismatches": mismatches}'),
    ("finality_strict", "environment/app/settlement.py",
     'if record["confirmations"] < self.cfg["finality_depth"]:',
     'if record["confirmations"] <= self.cfg["finality_depth"]:'),
    ("orphaned_settles", "environment/app/settlement.py",
     'if record["status"] == "orphaned":',
     'if False and record["status"] == "orphaned":'),
    ("frozen_off", "environment/app/settlement.py",
     "if sender in self.frozen or recipient in self.frozen:",
     "if False and (sender in self.frozen or recipient in self.frozen):"),
    ("self_transfer_off", "environment/app/settlement.py",
     "if sender == recipient:",
     "if False and sender == recipient:"),
    ("zero_address_off", "environment/app/settlement.py",
     "if sender == ZERO_ADDRESS or recipient == ZERO_ADDRESS:",
     "if False and (sender == ZERO_ADDRESS or recipient == ZERO_ADDRESS):"),
    ("amount_cap_off", "environment/app/settlement.py",
     'if amount_minor > self.cfg["max_amount_minor"]:',
     'if amount_minor > self.cfg["max_amount_minor"] * 10:'),
    ("denom_not_active_off", "environment/app/settlement.py",
     'if record["denom"] == "SETL" and pre_upgrade:',
     'if False and record["denom"] == "SETL" and pre_upgrade:'),
    ("denom_retired_off", "environment/app/settlement.py",
     'if record["denom"] == "LEG" and not pre_upgrade:',
     'if False and record["denom"] == "LEG" and not pre_upgrade:'),
    ("unknown_denom_off", "environment/app/settlement.py",
     'if record["denom"] not in ("LEG", "SETL"):',
     'if record["denom"] not in ("LEG", "SETL", "XYZ"):'),
    ("canonical_order_off", "environment/app/settlement.py",
     "for record in canonical_order(list(records)):",
     "for record in list(records):"),
    ("pending_required_off", "environment/app/settlement.py",
     '"required_confirmations": self.cfg["finality_depth"],',
     '"required_confirmations": self.cfg["finality_depth"] + 1,'),
    ("exporter_summary_order", "environment/app/exporter.py",
     "for key in SUMMARY_KEYS:", "for key in reversed(SUMMARY_KEYS):"),
    ("cli_chunk_size_gate", "environment/app/cli.py",
     "if args.chunk_size is not None and args.chunk_size <= 0:",
     "if args.chunk_size is not None and args.chunk_size < 0:"),
]


def run_one(name, relative, old, new, base):
    work = Path(tempfile.mkdtemp(dir=base))
    shutil.copytree(
        ROOT, work, dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(".git", "__pycache__",
                                      ".pytest_cache"))
    subprocess.run(
        [sys.executable, "-B", str(ROOT / "solution" / "apply_patch.py"),
         str(work), str(work / "solution" / "reference.patch")],
        check=True, capture_output=True)
    target = work / relative
    text = target.read_text(encoding="utf-8")
    if text.count(old) != 1:
        return {"name": name, "status": "anchor_error",
                "anchor_count": text.count(old)}
    target.write_text(text.replace(old, new), encoding="utf-8")
    started = time.perf_counter()
    run = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover",
         "-s", "tests"],
        cwd=work, capture_output=True, text=True, timeout=180)
    elapsed = round(time.perf_counter() - started, 3)
    tail = (run.stderr or run.stdout).strip().splitlines()
    return {
        "name": name,
        "status": "killed" if run.returncode != 0 else "survived",
        "exit_code": run.returncode,
        "elapsed_seconds": elapsed,
        "suite_tail": tail[-1] if tail else "",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(prog="run_mutants")
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    results = []
    with tempfile.TemporaryDirectory() as base:
        for name, relative, old, new in MUTANTS:
            result = run_one(name, relative, old, new, base)
            results.append(result)
            print(f"{name}: {result['status']}")
    killed = sum(1 for item in results if item["status"] == "killed")
    report = {
        "mutants_total": len(results),
        "mutants_killed": killed,
        "kill_rate": round(killed / len(results), 4) if results else 0,
        "results": results,
    }
    out_dir = Path(args.out_dir) if args.out_dir else ROOT / "audit"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "mutation_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    print(f"mutants_killed={killed}/{len(results)}")
    return 0 if killed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
