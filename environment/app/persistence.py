"""Settlement persistence backed by PostgreSQL through pg8000.

When PGHOST is present in the environment every migration result is
written to the real database inside one transaction: one row per
settlement, one row per balance delta and one run row carrying the
summary. Without PGHOST an in memory store with the same interface
serves local unit runs. Connections are always closed in a finally
block so a failed write cannot leak a session.
"""

from .errors import InfrastructureError
from .runtime import settings_from_env
from .serialization import canonical_json

SETTLEMENT_COLUMNS = (
    "tx_hash", "log_index", "block_number", "sender", "recipient",
    "denom_in", "amount_minor_in", "gross_setl", "fee_setl",
    "net_setl", "dust_fifths", "nonce", "leaf",
)


def _settlement_row(entry):
    return tuple(entry.get(column) for column in SETTLEMENT_COLUMNS)


class MemoryStore:
    """In memory stand in used only when no database is configured."""

    backend = "memory"

    def __init__(self):
        self.settlements = []
        self.balances = {}
        self.runs = []

    def ping(self):
        return True

    def save_result(self, result):
        for entry in result.get("settlements", []):
            self.settlements.append(dict(entry))
        for address, value in result.get("balances", {}).items():
            self.balances[address] = self.balances.get(address, 0) + value
        run = {"summary": dict(result.get("summary", {})),
               "settled_count": len(result.get("settlements", []))}
        self.runs.append(run)
        return {"backend": self.backend, "run_index": len(self.runs),
                "settlements_written": len(result.get("settlements", [])),
                "balances_written": len(result.get("balances", {}))}

    def counts(self):
        return {"settlements": len(self.settlements),
                "balances": len(self.balances),
                "runs": len(self.runs)}

    def describe(self):
        return {"backend": self.backend, "counts": self.counts()}


class PostgresStore:
    """Real PostgreSQL store using the pg8000 DBAPI driver."""

    backend = "postgres"

    def __init__(self, settings=None):
        self.settings = settings or settings_from_env()

    def _connect(self):
        import pg8000.dbapi

        return pg8000.dbapi.connect(
            host=self.settings.pg_host,
            port=self.settings.pg_port,
            database=self.settings.pg_database,
            user=self.settings.pg_user,
            password=self.settings.pg_password,
        )

    def ping(self):
        connection = None
        try:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                cursor.execute("SELECT 1")
                row = cursor.fetchone()
            finally:
                cursor.close()
            return bool(row) and row[0] == 1
        except Exception as exc:
            raise InfrastructureError(f"postgres ping failed: {exc}")
        finally:
            if connection is not None:
                connection.close()

    def save_result(self, result):
        settlements = result.get("settlements", [])
        balances = result.get("balances", {})
        summary = result.get("summary", {})
        connection = None
        try:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "INSERT INTO migration_runs (summary_json, "
                    "settled_count, merkle_root) VALUES (%s, %s, %s) "
                    "RETURNING run_id",
                    (canonical_json(summary), len(settlements),
                     str(summary.get("merkle_root", ""))))
                run_id = cursor.fetchone()[0]
                for entry in settlements:
                    cursor.execute(
                        "INSERT INTO settlements (run_id, tx_hash, "
                        "log_index, block_number, sender, recipient, "
                        "denom_in, amount_minor_in, gross_setl, fee_setl, "
                        "net_setl, dust_fifths, nonce, leaf) VALUES "
                        "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                        "%s, %s, %s) ON CONFLICT (tx_hash, log_index) "
                        "DO UPDATE SET run_id = EXCLUDED.run_id, "
                        "gross_setl = EXCLUDED.gross_setl, "
                        "fee_setl = EXCLUDED.fee_setl, "
                        "net_setl = EXCLUDED.net_setl, "
                        "dust_fifths = EXCLUDED.dust_fifths, "
                        "leaf = EXCLUDED.leaf",
                        (run_id,) + _settlement_row(entry))
                for address in sorted(balances):
                    cursor.execute(
                        "INSERT INTO balance_deltas (run_id, address, "
                        "delta_setl) VALUES (%s, %s, %s)",
                        (run_id, address, balances[address]))
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
            return {"backend": self.backend, "run_id": run_id,
                    "settlements_written": len(settlements),
                    "balances_written": len(balances)}
        except InfrastructureError:
            raise
        except Exception as exc:
            raise InfrastructureError(f"postgres write failed: {exc}")
        finally:
            if connection is not None:
                connection.close()

    def counts(self):
        connection = None
        try:
            connection = self._connect()
            cursor = connection.cursor()
            try:
                counts = {}
                for table in ("settlements", "balance_deltas",
                              "migration_runs"):
                    cursor.execute(f"SELECT COUNT(*) FROM {table}")
                    counts[table] = cursor.fetchone()[0]
                return counts
            finally:
                cursor.close()
        except Exception as exc:
            raise InfrastructureError(f"postgres count failed: {exc}")
        finally:
            if connection is not None:
                connection.close()

    def describe(self):
        return {"backend": self.backend,
                "host": self.settings.pg_host,
                "database": self.settings.pg_database}


def open_store(settings=None):
    """Postgres store when PGHOST is set, memory store otherwise."""
    resolved = settings or settings_from_env()
    if resolved.live_database:
        return PostgresStore(resolved)
    return MemoryStore()
