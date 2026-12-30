"""Operational reporting over a migration result.

Reports turn the result document into the lines an operator reads in
a runbook: bucket counts, money totals in decimal form, the largest
balance movements and the commitment root. Rendering is separate
from the exporter module, which owns the file formats.
"""

from .addresses import short_address
from .amounts import amount_band, format_minor, format_signed_minor
from .ledger import top_accounts
from .metrics import bucket_shares

SUMMARY_ORDER = (
    "input_count",
    "settled_count",
    "pending_count",
    "rejected_count",
    "duplicate_count",
    "orphaned_count",
    "total_gross_setl",
    "total_net_setl",
    "total_fees_setl",
    "total_dust_fifths",
    "merkle_root",
)


def summary_lines(result):
    summary = result.get("summary", {})
    return [f"{key}: {summary.get(key)}" for key in SUMMARY_ORDER]


def money_lines(result):
    summary = result.get("summary", {})
    return [
        "gross_setl_decimal: " + format_minor(
            summary.get("total_gross_setl", 0)),
        "net_setl_decimal: " + format_minor(
            summary.get("total_net_setl", 0)),
        "fees_setl_decimal: " + format_minor(
            summary.get("total_fees_setl", 0)),
    ]


def balance_lines(result, limit=5):
    lines = []
    for item in top_accounts(result.get("balances", {}), limit):
        lines.append(
            f"{short_address(item['address'])} "
            f"{format_signed_minor(item['balance'])} SETL")
    return lines


def rejection_lines(result):
    counts = {}
    for entry in result.get("rejected", []):
        counts[entry["reason"]] = counts.get(entry["reason"], 0) + 1
    return [f"{reason}: {counts[reason]}" for reason in sorted(counts)]


def report_dict(result):
    summary = result.get("summary", {})
    return {
        "summary": {key: summary.get(key) for key in SUMMARY_ORDER},
        "bucket_shares_percent": bucket_shares(summary),
        "money_decimal": {
            "gross": format_minor(summary.get("total_gross_setl", 0)),
            "net": format_minor(summary.get("total_net_setl", 0)),
            "fees": format_minor(summary.get("total_fees_setl", 0)),
        },
        "gross_band": amount_band(summary.get("total_gross_setl", 0)),
        "top_accounts": top_accounts(result.get("balances", {})),
        "rejection_reasons": rejection_lines(result),
        "balance_total": sum(result.get("balances", {}).values()),
    }


def render_report(result):
    lines = ["Settlement migration report", ""]
    lines.extend(summary_lines(result))
    lines.append("")
    lines.extend(money_lines(result))
    lines.append("")
    lines.append("Largest balance movements:")
    lines.extend(balance_lines(result) or ["none"])
    return "\n".join(lines) + "\n"
