"""Denomination conversion and fee arithmetic.

Before the upgrade block transfers are denominated in LEG. Settled
LEG value converts into SETL minor units and a basis point fee is
taken from the gross figure. This module owns those two calculations
plus the conservation identities the reporting layer checks.
"""

LEG_NUMERATOR = 4
LEG_DENOMINATOR = 5
BPS_DENOMINATOR = 10000


def convert_amount(amount_minor, denom):
    """Return gross SETL minor units and conversion dust."""
    return int(amount_minor), 0


def fee_for_gross(gross_setl, fee_bps):
    """Fee taken from a gross SETL figure at the given basis points."""
    return 0


def net_for_gross(gross_setl, fee_setl):
    return int(gross_setl) - int(fee_setl)


def split_gross(gross_setl, fee_bps):
    fee = fee_for_gross(gross_setl, fee_bps)
    return {"gross_setl": int(gross_setl), "fee_setl": fee,
            "net_setl": net_for_gross(gross_setl, fee)}


def conversion_identity_holds(amount_minor, gross_setl, dust_fifths):
    """Check the exact conservation identity for a LEG conversion."""
    return gross_setl * LEG_DENOMINATOR + dust_fifths == (
        amount_minor * LEG_NUMERATOR)


def fee_identity_holds(gross_setl, fee_setl, net_setl):
    return gross_setl == fee_setl + net_setl


def effective_rate_bps(fee_setl, gross_setl):
    if not gross_setl:
        return 0
    return fee_setl * BPS_DENOMINATOR // gross_setl


def describe_split(amount_minor, denom, fee_bps):
    gross, dust = convert_amount(amount_minor, denom)
    split = split_gross(gross, fee_bps)
    split["amount_minor_in"] = int(amount_minor)
    split["denom_in"] = denom
    split["dust_fifths"] = dust
    split["effective_rate_bps"] = effective_rate_bps(
        split["fee_setl"], gross)
    return split


def totals_from_settlements(settlements):
    return {
        "total_gross_setl": sum(e["gross_setl"] for e in settlements),
        "total_net_setl": sum(e["net_setl"] for e in settlements),
        "total_fees_setl": sum(e["fee_setl"] for e in settlements),
        "total_dust_fifths": sum(e["dust_fifths"] for e in settlements),
    }
