"""Health reporting for the API service and its backing stores.

The health document names each dependency, whether it is backed by a
live service or the in memory stand in, and whether a real probe
succeeded. The HTTP layer maps an unhealthy document to status 503.
"""

from .cache_store import open_cache
from .errors import error_payload
from .persistence import open_store
from .runtime import settings_from_env


def probe_store(store=None, settings=None):
    resolved = store or open_store(settings)
    try:
        ok = bool(resolved.ping())
        return {"backend": resolved.backend, "ok": ok}
    except Exception as exc:
        return {"backend": resolved.backend, "ok": False,
                "error": error_payload(exc)}


def probe_cache(cache=None, settings=None):
    resolved = cache or open_cache(settings)
    try:
        ok = bool(resolved.ping())
        return {"backend": resolved.backend, "ok": ok}
    except Exception as exc:
        return {"backend": resolved.backend, "ok": False,
                "error": error_payload(exc)}


def check_health(settings=None, store=None, cache=None):
    resolved = settings or settings_from_env()
    database = probe_store(store, resolved)
    cache_state = probe_cache(cache, resolved)
    ok = database["ok"] and cache_state["ok"]
    return {
        "status": "ok" if ok else "degraded",
        "ok": ok,
        "database": database,
        "cache": cache_state,
        "live_database": resolved.live_database,
        "live_cache": resolved.live_cache,
    }


def health_status_code(health):
    return 200 if health.get("ok") else 503
