"""Record shape checks that run before any settlement gate.

A legacy record is a plain mapping with eleven fields. This module
answers structural questions about a record so the engine can sort
and route it: which fields are present, whether the numeric fields
are usable integers, and where the record sits in canonical order.
"""

RECORD_FIELDS = (
    "tx_hash",
    "log_index",
    "block_number",
    "tx_index",
    "sender",
    "recipient",
    "amount",
    "denom",
    "nonce",
    "confirmations",
    "status",
)

NUMERIC_FIELDS = (
    "log_index",
    "block_number",
    "tx_index",
    "nonce",
    "confirmations",
)

KNOWN_STATUSES = ("canonical", "orphaned")
KNOWN_DENOMS = ("LEG", "SETL")


def missing_fields(record):
    if not isinstance(record, dict):
        return list(RECORD_FIELDS)
    return [field for field in RECORD_FIELDS if field not in record]


def has_all_fields(record):
    return not missing_fields(record)


def is_non_negative_int(value):
    return type(value) is int and value >= 0


def numeric_fields_ok(record):
    if not isinstance(record, dict):
        return False
    return all(is_non_negative_int(record.get(field))
               for field in NUMERIC_FIELDS)


def status_known(record):
    return isinstance(record, dict) and record.get("status") in KNOWN_STATUSES


def denom_known(record):
    return isinstance(record, dict) and record.get("denom") in KNOWN_DENOMS


def shape_problems(record):
    """List of structural problems, empty when the shape is usable."""
    problems = []
    if not isinstance(record, dict):
        return ["not_a_mapping"]
    for field in missing_fields(record):
        problems.append("missing_" + field)
    if not numeric_fields_ok(record):
        problems.append("numeric_fields")
    if not status_known(record):
        problems.append("status")
    return problems


def shape_ok(record):
    return not shape_problems(record)


def sort_key(record):
    """Canonical processing order for one record."""
    if not isinstance(record, dict):
        return (0, 0, 0, "")
    return (
        record.get("block_number") if is_non_negative_int(
            record.get("block_number")) else 0,
        record.get("tx_index") if is_non_negative_int(
            record.get("tx_index")) else 0,
        record.get("log_index") if is_non_negative_int(
            record.get("log_index")) else 0,
        str(record.get("tx_hash", "")).lower(),
    )


def canonical_order(records):
    return sorted(records, key=sort_key)


def record_identity(record):
    """Duplicate slot identity: transaction hash plus log index."""
    return (str(record.get("tx_hash", "")).strip().lower(),
            record.get("log_index"))


def describe_record(record):
    if not isinstance(record, dict):
        return {"shape_ok": False, "problems": ["not_a_mapping"]}
    return {
        "shape_ok": shape_ok(record),
        "problems": shape_problems(record),
        "identity": list(record_identity(record)),
        "status": record.get("status"),
        "denom": record.get("denom"),
    }
