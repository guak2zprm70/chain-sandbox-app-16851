"""Legacy export helpers, pre upgrade.

First pass exports for the operations team. The CSV shape and the
summary report predate the upgraded ledger format in instruction.md.
"""

SETTLEMENT_COLUMNS = [
    "tx_hash", "log_index", "block_number", "sender", "recipient",
    "denom_in", "amount_minor_in", "gross_setl", "fee_setl", "net_setl",
    "dust_fifths", "nonce", "leaf",
]
SUMMARY_KEYS = [
    "input_count", "settled_count", "pending_count", "rejected_count",
    "duplicate_count", "orphaned_count", "total_gross_setl",
    "total_net_setl", "total_fees_setl", "total_dust_fifths",
    "merkle_root",
]


def settlements_csv(result):
    lines = [",".join(SETTLEMENT_COLUMNS)]
    for entry in result["settlements"]:
        lines.append(",".join(str(entry[column])
                              for column in SETTLEMENT_COLUMNS))
    return "\n".join(lines) + "\n"


def rejected_csv(result):
    lines = ["tx_hash,log_index,reason"]
    for entry in result["rejected"]:
        lines.append(f"{entry['tx_hash']},{entry['log_index']},"
                     f"{entry['reason']}")
    return "\n".join(lines) + "\n"


def summary_markdown(result):
    summary = result["summary"]
    return ("# Settlement migration summary\n\n"
            f"Settled: {summary['settled_count']}\n")
