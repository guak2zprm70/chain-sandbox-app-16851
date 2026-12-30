"""Main entrypoint wiring every application module together.

Modes:
    python3 -m app.main            serve HTTP on API_HOST and API_PORT
    python3 -m app.main summary    run the seeded snapshot and report
    python3 -m app.main health     print the health document

The migration callback resolves the settlement engine at call time
and then persists and caches the result, so HTTP behaviour always
matches the current engine code in the tree.
"""

import sys

from . import addresses, amounts, audit_trail, cache_store, checkpoint
from . import cli, config, dedupe, errors, exporter, fees, health
from . import http_service, ledger, merkle, metrics, nonce, persistence
from . import reconciliation, reporting, runtime, seed_chain, serialization
from . import settlement, validation


def migrate_and_store(records, config_value=None, settings=None,
                      store=None, cache=None):
    """Run the engine, persist the result and cache the summary."""
    from .settlement import migrate_batch

    result = migrate_batch(records, config_value)
    resolved_store = store or persistence.open_store(settings)
    resolved_cache = cache or cache_store.open_cache(settings)
    result["persistence"] = resolved_store.save_result(result)
    result["cache"] = resolved_cache.cache_result(result)
    return result


def operations_report(settings=None):
    """Exercise the full module surface over the seeded snapshot."""
    resolved = settings or runtime.settings_from_env()
    records, seed_config = seed_chain.build_snapshot()
    large_records, large_config = seed_chain.build_large_snapshot(60)
    trail = audit_trail.AuditTrail()
    run_metrics = metrics.RunMetrics()
    run_metrics.timer.start("seed_migration")
    store = persistence.MemoryStore()
    cache = cache_store.MemoryCache()
    result = migrate_and_store(records, seed_config, resolved,
                               store, cache)
    run_metrics.timer.stop()
    run_metrics.record_result(result)
    trail.append("seed_migration", {"input_count": len(records)})
    migrator = settlement.CheckpointedMigrator(seed_config)
    chunk_report = migrator.add_chunk(records[:4])
    state = migrator.export_state()
    resumed = settlement.CheckpointedMigrator.from_state(
        serialization.json_round_trip(state))
    resumed.add_chunk(records[4:])
    final = resumed.finalize()
    book = ledger.BalanceBook(result["balances"])
    slots = dedupe.SeenSlots()
    for record in records:
        slots.claim(record)
    tracker = nonce.NonceTracker(
        config.starting_nonce_table(seed_config))
    for entry in result["settlements"]:
        tracker.observe(entry["sender"], entry["nonce"])
    first = result["settlements"][0] if result["settlements"] else None
    report = {
        "settings": resolved.describe(),
        "config": config.describe_config(seed_config),
        "config_fingerprint": config.config_fingerprint(seed_config),
        "known_config_keys": config.known_config_keys(seed_config),
        "unknown_config_keys": config.unknown_config_keys(seed_config),
        "summary": result["summary"],
        "large_input_count": len(large_records),
        "large_config": config.describe_config(large_config),
        "report": reporting.report_dict(result),
        "report_text_lines": len(reporting.render_report(result)
                                 .splitlines()),
        "summary_lines": reporting.summary_lines(result),
        "money_lines": reporting.money_lines(result),
        "balance_lines": reporting.balance_lines(result),
        "rejection_lines": reporting.rejection_lines(result),
        "exports": {name: len(text) for name, text
                    in exporter.export_bundle(result).items()},
        "health": health.check_health(resolved, store, cache),
        "health_status_code": health.health_status_code(
            health.check_health(resolved, store, cache)),
        "store": store.describe(),
        "cache": cache.describe(),
        "cached_summary": cache.latest_summary(),
        "metrics": run_metrics.snapshot(),
        "bucket_shares": metrics.bucket_shares(result["summary"]),
        "audit": trail.describe(),
        "audit_for_result": audit_trail.trail_for_result(
            result).describe(),
        "checkpoint": checkpoint.describe_state(state),
        "chunk_report": chunk_report,
        "final_checkpoint": final.get("checkpoint"),
        "genesis_hash": checkpoint.GENESIS_STATE_HASH,
        "chunk_digest": checkpoint.chunk_digest(records[:2]),
        "ledger": book.describe(),
        "ledger_total": ledger.balance_total(result["balances"]),
        "top_accounts": ledger.top_accounts(result["balances"]),
        "slots": slots.describe(),
        "nonces": tracker.describe(),
        "nonce_gaps": nonce.sequence_gaps([0, 1, 3]),
        "nonce_sequential": nonce.is_sequential([0, 1, 2]),
        "merkle": merkle.describe_commitment(result["settlements"]),
        "merkle_root": settlement.compute_merkle_root(
            result["settlements"]),
        "reconciliation": reconciliation.describe_reconciliation(
            result["balances"], result),
        "reconcile_verdict": settlement.reconcile(
            result["balances"], result),
        "validation": [validation.describe_record(record)
                       for record in records[:2]],
        "canonical_first": validation.record_identity(
            validation.canonical_order(records)[0]),
        "shape_problems": validation.shape_problems(records[0]),
        "amounts": amounts.describe_amount(
            result["summary"]["total_gross_setl"]),
        "amount_bands": amounts.total_by_band(
            [entry["gross_setl"] for entry in result["settlements"]]),
        "amount_format": amounts.format_signed_minor(
            result["summary"]["total_net_setl"]),
        "amount_split": amounts.split_whole_fraction(
            result["summary"]["total_fees_setl"]),
        "amount_clamp": amounts.clamp_minor(10, 5),
        "amount_sum": amounts.sum_minor(
            [entry["fee_setl"] for entry in result["settlements"]]),
        "fee_split": fees.describe_split(10000000, "SETL", 25),
        "fee_totals": fees.totals_from_settlements(result["settlements"]),
        "fee_identities": [
            fees.conversion_identity_holds(5, 4, 0),
            fees.fee_identity_holds(100, 25, 75),
        ],
        "address_sample": addresses.describe_address(
            first["sender"]) if first else None,
        "address_same": addresses.same_account(
            first["sender"], first["sender"].upper().replace("0X", "0x"))
        if first else False,
        "address_sorted": addresses.sort_addresses(
            list(result["balances"])[:3]),
        "zero_address": addresses.is_zero_address(
            settlement.ZERO_ADDRESS),
        "errors": [errors.error_payload(errors.ConfigError("sample")),
                   errors.known_reason("nonce_gap"),
                   errors.reason_index("nonce_gap"),
                   errors.is_migration_error(errors.AmountError())],
        "serialization": {
            "checksum": serialization.checksum_of(result["summary"]),
            "json_safe": serialization.is_json_safe(result["summary"]),
            "frozen": serialization.freeze({"a": 1}),
            "thawed": serialization.thaw('{"a": 1}'),
            "merged": serialization.merge_mappings({"a": 1}, {"b": 2}),
            "picked": serialization.pick(result["summary"],
                                         ["settled_count"]),
            "omitted": sorted(serialization.omit(
                result["summary"], ["merkle_root"])),
            "digest": serialization.digest_text("chain"),
            "digest_bytes": serialization.digest_bytes(b"chain"),
            "pretty_lines": len(serialization.pretty_json(
                result["summary"]).splitlines()),
        },
        "cli_parser": cli.build_parser().prog,
        "seed_records": len(records),
        "http_handler": http_service.make_handler(
            lambda recs, cfg: migrate_and_store(
                recs, cfg, resolved, store, cache),
            resolved, store, cache).__name__,
    }
    trail.append("operations_report", {"settled_count":
                                       result["summary"]["settled_count"]})
    report["audit"] = trail.describe()
    return report


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    settings = runtime.settings_from_env()
    if args and args[0] == "summary":
        print(serialization.pretty_json(operations_report(settings)),
              end="")
        return 0
    if args and args[0] == "health":
        document = health.check_health(settings)
        print(serialization.pretty_json(document), end="")
        return 0 if document["ok"] else 1
    store = persistence.open_store(settings)
    cache = cache_store.open_cache(settings)

    def callback(records, config_value):
        return migrate_and_store(records, config_value, settings,
                                 store, cache)

    http_service.serve(settings.api_host, settings.api_port, callback,
                       settings, store, cache)
    return 0


if __name__ == "__main__":
    sys.exit(main())
