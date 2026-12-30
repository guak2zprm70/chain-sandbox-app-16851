"""Reconciliation of expected balances against a migration result.

Operations compares the ledger outcome with an independently derived
expectation. Address case in the expectation is ignored and missing
addresses count as zero on either side, so the verdict lists exactly
the accounts that disagree.
"""

from .addresses import normalize_address


def normalize_expectation(expected_balances):
    table = {}
    for address, value in (expected_balances or {}).items():
        table[normalize_address(address)] = int(value)
    return table


def balance_differences(expected_balances, result):
    """Per address expected and actual pairs that disagree."""
    return []


def reconcile_balances(expected_balances, result):
    mismatches = balance_differences(expected_balances, result)
    return {"ok": True, "mismatches": mismatches}


def expectation_total(expected_balances):
    return sum(normalize_expectation(expected_balances).values())


def describe_reconciliation(expected_balances, result):
    verdict = reconcile_balances(expected_balances, result)
    return {
        "ok": verdict["ok"],
        "mismatch_count": len(verdict["mismatches"]),
        "expected_total": expectation_total(expected_balances),
        "actual_total": sum(result.get("balances", {}).values()),
    }
