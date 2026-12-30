"""Migration configuration defaults and resolution.

One configuration document drives the upgrade block, the finality
window, the fee schedule, the fee vault, frozen counterparties, the
starting nonce table and the amount cap. Every entrypoint resolves
the same defaults through this module so batch, chunked, CLI and HTTP
runs cannot drift apart.
"""

from .serialization import checksum_of

DEFAULT_CONFIG = {
    "upgrade_block": 1000,
    "finality_depth": 12,
    "fee_bps": 25,
    "fee_vault": "0x" + "0" * 38 + "fe",
    "frozen_addresses": [],
    "starting_nonces": {},
    "max_amount_minor": 10 ** 15,
}

CONFIG_KEYS = tuple(DEFAULT_CONFIG.keys())


def default_config():
    """A fresh copy of the default configuration."""
    cfg = dict(DEFAULT_CONFIG)
    cfg["frozen_addresses"] = list(DEFAULT_CONFIG["frozen_addresses"])
    cfg["starting_nonces"] = dict(DEFAULT_CONFIG["starting_nonces"])
    return cfg


def resolve_config(config=None):
    """Merge a caller configuration over the defaults."""
    cfg = default_config()
    if config:
        cfg.update(config)
    return cfg


def config_fingerprint(config=None):
    """Checksum of the resolved configuration for audit records."""
    return checksum_of(resolve_config(config))


def describe_config(config=None):
    cfg = resolve_config(config)
    return {
        "upgrade_block": cfg["upgrade_block"],
        "finality_depth": cfg["finality_depth"],
        "fee_bps": cfg["fee_bps"],
        "fee_vault": cfg["fee_vault"],
        "frozen_count": len(cfg.get("frozen_addresses") or []),
        "starting_nonce_count": len(cfg.get("starting_nonces") or {}),
        "max_amount_minor": cfg["max_amount_minor"],
        "fingerprint": config_fingerprint(config),
    }


def frozen_set(config=None):
    cfg = resolve_config(config)
    return {str(item).strip().lower()
            for item in cfg.get("frozen_addresses") or []}


def starting_nonce_table(config=None):
    cfg = resolve_config(config)
    table = {}
    for address, nonce in (cfg.get("starting_nonces") or {}).items():
        table[str(address).strip().lower()] = nonce
    return table


def with_overrides(config, **overrides):
    """Resolved configuration with selected keys replaced."""
    cfg = resolve_config(config)
    cfg.update(overrides)
    return cfg


def known_config_keys(config):
    if not isinstance(config, dict):
        return []
    return sorted(key for key in config if key in CONFIG_KEYS)


def unknown_config_keys(config):
    if not isinstance(config, dict):
        return []
    return sorted(key for key in config if key not in CONFIG_KEYS)
