"""Amount reading and rendering for the settlement ledger.

Amounts travel through the migration as integer minor units with six
fractional digits. This module owns the conversion between the decimal
string form found in legacy records and the integer form used by the
ledger, plus rendering helpers for reports and exports.
"""

MINOR_PER_UNIT = 1000000
FRACTION_DIGITS = 6


def parse_amount(value):
    """Return integer minor units for a decimal amount string."""
    return int(round(float(value) * MINOR_PER_UNIT))


def format_minor(minor):
    """Render integer minor units as a fixed six digit decimal."""
    sign = "-" if minor < 0 else ""
    magnitude = abs(int(minor))
    whole, fraction = divmod(magnitude, MINOR_PER_UNIT)
    return f"{sign}{whole}.{fraction:06d}"


def format_signed_minor(minor):
    """Render minor units with an explicit sign for balance reports."""
    if minor > 0:
        return "+" + format_minor(minor)
    return format_minor(minor)


def sum_minor(values):
    """Sum an iterable of minor unit integers."""
    total = 0
    for value in values:
        total += int(value)
    return total


def amount_band(minor):
    """Coarse size band used by operational reporting."""
    magnitude = abs(int(minor))
    if magnitude == 0:
        return "zero"
    if magnitude < MINOR_PER_UNIT:
        return "dust"
    if magnitude < 1000 * MINOR_PER_UNIT:
        return "standard"
    if magnitude < 1000000 * MINOR_PER_UNIT:
        return "large"
    return "whale"


def split_whole_fraction(minor):
    """Split minor units into whole and fractional components."""
    sign = -1 if minor < 0 else 1
    whole, fraction = divmod(abs(int(minor)), MINOR_PER_UNIT)
    return sign * whole, fraction


def clamp_minor(minor, cap):
    """Clamp a minor unit value into the range zero through cap."""
    if minor < 0:
        return 0
    if minor > cap:
        return cap
    return minor


def describe_amount(minor):
    """Small mapping used by the operations summary."""
    whole, fraction = split_whole_fraction(minor)
    return {
        "minor": int(minor),
        "decimal": format_minor(minor),
        "whole": whole,
        "fraction": fraction,
        "band": amount_band(minor),
    }


def total_by_band(values):
    """Count amounts per size band, keeping every band present."""
    counts = {"zero": 0, "dust": 0, "standard": 0, "large": 0, "whale": 0}
    for value in values:
        counts[amount_band(value)] += 1
    return counts
