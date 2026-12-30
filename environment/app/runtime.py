"""Runtime settings read from the process environment.

The compose stack wires service names and credentials through
environment variables. Reading them in one place keeps the API, the
CLI and the verification entrypoint in agreement about which backing
services are expected to exist.
"""

import os
from dataclasses import dataclass


@dataclass
class RuntimeSettings:
    pg_host: str = ""
    pg_port: int = 5432
    pg_database: str = "chain_lab"
    pg_user: str = "chain"
    pg_password: str = ""
    redis_host: str = ""
    redis_port: int = 6379
    api_host: str = "0.0.0.0"
    api_port: int = 8080
    require_live_infra: bool = False

    @property
    def live_database(self):
        return bool(self.pg_host)

    @property
    def live_cache(self):
        return bool(self.redis_host)

    def describe(self):
        return {
            "pg_host": self.pg_host or None,
            "pg_port": self.pg_port,
            "pg_database": self.pg_database,
            "pg_user": self.pg_user,
            "redis_host": self.redis_host or None,
            "redis_port": self.redis_port,
            "api_host": self.api_host,
            "api_port": self.api_port,
            "require_live_infra": self.require_live_infra,
            "live_database": self.live_database,
            "live_cache": self.live_cache,
        }


def _int_env(env, name, default):
    raw = env.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def settings_from_env(env=None):
    source = os.environ if env is None else env
    return RuntimeSettings(
        pg_host=str(source.get("PGHOST", "") or ""),
        pg_port=_int_env(source, "PGPORT", 5432),
        pg_database=str(source.get("PGDATABASE", "chain_lab")),
        pg_user=str(source.get("PGUSER", "chain")),
        pg_password=str(source.get("PGPASSWORD", "") or ""),
        redis_host=str(source.get("REDIS_HOST", "") or ""),
        redis_port=_int_env(source, "REDIS_PORT", 6379),
        api_host=str(source.get("API_HOST", "0.0.0.0")),
        api_port=_int_env(source, "API_PORT", 8080),
        require_live_infra=str(
            source.get("REQUIRE_LIVE_INFRA", "")).strip() in ("1", "true"),
    )


def live_infra_required(env=None):
    return settings_from_env(env).require_live_infra
