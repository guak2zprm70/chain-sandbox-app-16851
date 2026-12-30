"""Typed errors shared by the settlement migration modules.

The public contract reports most record level problems as rejection
reasons inside the result document instead of raising. Exceptions are
reserved for caller mistakes such as an invalid configuration, a
tampered checkpoint state, or an infrastructure failure that prevents
the run from producing a trustworthy result at all.
"""


class MigrationError(ValueError):
    """Base class for migration caller errors.

    It subclasses ValueError so existing callers that guard the public
    API with a plain ValueError handler keep working unchanged.
    """

    reason = "migration_error"

    def __init__(self, message=None):
        super().__init__(message or self.reason)
        self.message = message or self.reason

    def as_dict(self):
        return {"error": self.reason, "message": self.message}


class ConfigError(MigrationError):
    """Raised when a migration configuration value is not usable."""

    reason = "invalid_config"


class CheckpointError(MigrationError):
    """Raised when an exported checkpoint state cannot be trusted."""

    reason = "invalid_checkpoint"


class AmountError(MigrationError):
    """Raised when an amount string cannot be read as minor units."""

    reason = "invalid_amount"


class AddressError(MigrationError):
    """Raised when an address or transaction hash is malformed."""

    reason = "invalid_address"


class InfrastructureError(MigrationError):
    """Raised when a backing service cannot be reached or written."""

    reason = "infrastructure_unavailable"


def error_payload(exc):
    """Render an exception as a small JSON safe mapping."""
    if isinstance(exc, MigrationError):
        return exc.as_dict()
    return {"error": type(exc).__name__, "message": str(exc)}


def is_migration_error(exc):
    return isinstance(exc, MigrationError)


KNOWN_REASONS = (
    "malformed_record",
    "invalid_tx_hash",
    "invalid_address",
    "self_transfer",
    "invalid_amount",
    "amount_too_large",
    "denom_not_active",
    "denom_retired",
    "unknown_denom",
    "frozen_account",
    "duplicate_conflict",
    "nonce_replay",
    "nonce_gap",
)


def known_reason(reason):
    """Return True when a rejection reason belongs to the contract."""
    return reason in KNOWN_REASONS


def reason_index(reason):
    """Position of a reason in the documented gate order, or -1."""
    try:
        return KNOWN_REASONS.index(reason)
    except ValueError:
        return -1
