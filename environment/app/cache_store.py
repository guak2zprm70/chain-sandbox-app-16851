"""Summary cache backed by Redis through the redis-py client.

When REDIS_HOST is present the latest migration summary, the merkle
root and the settled transaction index live in the real cache with a
bounded time to live. Without REDIS_HOST an in memory mapping with
the same interface serves local unit runs. Clients are closed in a
finally block after every operation batch.
"""

import time

from .errors import InfrastructureError
from .runtime import settings_from_env
from .serialization import canonical_json, load_json_text

SUMMARY_KEY = "chain:latest_summary"
MERKLE_KEY = "chain:latest_merkle_root"
SETTLED_SET_KEY = "chain:settled_tx_hashes"
DEFAULT_TTL_SECONDS = 3600


class MemoryCache:
    """In memory stand in used only when no cache is configured."""

    backend = "memory"

    def __init__(self):
        self._values = {}
        self._sets = {}
        self._expiry = {}

    def ping(self):
        return True

    def setex(self, key, ttl_seconds, value):
        self._values[key] = value
        self._expiry[key] = time.time() + ttl_seconds
        return True

    def get(self, key):
        if key in self._expiry and self._expiry[key] < time.time():
            self._values.pop(key, None)
            self._expiry.pop(key, None)
            return None
        return self._values.get(key)

    def delete(self, key):
        existed = key in self._values or key in self._sets
        self._values.pop(key, None)
        self._sets.pop(key, None)
        self._expiry.pop(key, None)
        return 1 if existed else 0

    def sadd(self, key, *members):
        bucket = self._sets.setdefault(key, set())
        before = len(bucket)
        bucket.update(members)
        return len(bucket) - before

    def smembers(self, key):
        return sorted(self._sets.get(key, set()))

    def ttl(self, key):
        if key not in self._expiry:
            return -1
        return max(0, int(self._expiry[key] - time.time()))

    def cache_result(self, result, ttl_seconds=DEFAULT_TTL_SECONDS):
        summary = result.get("summary", {})
        self.setex(SUMMARY_KEY, ttl_seconds, canonical_json(summary))
        self.setex(MERKLE_KEY, ttl_seconds,
                   str(summary.get("merkle_root", "")))
        hashes = [entry["tx_hash"] for entry in result.get("settlements", [])]
        added = self.sadd(SETTLED_SET_KEY, *hashes) if hashes else 0
        return {"backend": self.backend, "summary_key": SUMMARY_KEY,
                "merkle_key": MERKLE_KEY, "settled_added": added,
                "ttl_seconds": ttl_seconds}

    def latest_summary(self):
        raw = self.get(SUMMARY_KEY)
        return load_json_text(raw) if raw else None

    def describe(self):
        return {"backend": self.backend, "keys": sorted(self._values)}


class RedisCache:
    """Real Redis cache using the redis-py client over TCP."""

    backend = "redis"

    def __init__(self, settings=None):
        self.settings = settings or settings_from_env()

    def _client(self):
        import redis

        return redis.Redis(
            host=self.settings.redis_host,
            port=self.settings.redis_port,
            socket_connect_timeout=5,
            socket_timeout=5,
            decode_responses=True,
        )

    def ping(self):
        client = None
        try:
            client = self._client()
            return bool(client.ping())
        except Exception as exc:
            raise InfrastructureError(f"redis ping failed: {exc}")
        finally:
            if client is not None:
                client.close()

    def cache_result(self, result, ttl_seconds=DEFAULT_TTL_SECONDS):
        summary = result.get("summary", {})
        hashes = [entry["tx_hash"] for entry in result.get("settlements", [])]
        client = None
        try:
            client = self._client()
            client.setex(SUMMARY_KEY, ttl_seconds, canonical_json(summary))
            client.setex(MERKLE_KEY, ttl_seconds,
                         str(summary.get("merkle_root", "")))
            added = client.sadd(SETTLED_SET_KEY, *hashes) if hashes else 0
            client.expire(SETTLED_SET_KEY, ttl_seconds)
            return {"backend": self.backend, "summary_key": SUMMARY_KEY,
                    "merkle_key": MERKLE_KEY, "settled_added": int(added),
                    "ttl_seconds": ttl_seconds}
        except Exception as exc:
            raise InfrastructureError(f"redis write failed: {exc}")
        finally:
            if client is not None:
                client.close()

    def latest_summary(self):
        client = None
        try:
            client = self._client()
            raw = client.get(SUMMARY_KEY)
            return load_json_text(raw) if raw else None
        except Exception as exc:
            raise InfrastructureError(f"redis read failed: {exc}")
        finally:
            if client is not None:
                client.close()

    def describe(self):
        return {"backend": self.backend, "host": self.settings.redis_host,
                "port": self.settings.redis_port}


def open_cache(settings=None):
    """Redis cache when REDIS_HOST is set, memory cache otherwise."""
    resolved = settings or settings_from_env()
    if resolved.live_cache:
        return RedisCache(resolved)
    return MemoryCache()
