# Blockchain settlement migration and upgrade

## Runbook opening

Build the container first, then work inside the isolated stack:

    docker compose build --no-cache
    docker compose run --rm solve
    docker compose run --rm verify
    docker compose down -v --remove-orphans

The solve surface is the `environment/` folder only. The image pins
Python 3.12.7 and installs the locked drivers from
`requirements.lock`: pg8000 1.31.2 for PostgreSQL and redis 5.2.1
for the cache, with their pinned transitive dependencies. The
compose stack runs on an internal bridge network with five services:
`db` is PostgreSQL 16.4 with the schema in `environment/db/init/`,
`cache` is Redis 7.2, `api` serves HTTP on port 8080, `solve` mounts
only the starter source, and `verify` runs the full suite including
live integration checks against the real database, cache and API.
Teardown is the single compose down command above, which removes
containers, volumes and orphans in one step.

## Situation

A settlement chain is upgrading at a fixed block. Before the upgrade
block, transfers are denominated in LEG. From the upgrade block onward,
only SETL is valid. The operations team must migrate a large legacy
snapshot into the upgraded ledger without losing or inventing a single
minor unit, while fork records, replays, frozen counterparties, and
unfinalized transfers are kept out of the settled set. The starter
engine in `environment/app/settlement.py` and its helper modules
predate the upgrade rules. Rewrite the engine so the contract below
holds exactly, keeping the operations modules wired through the main
entrypoint in `environment/app/main.py`.

## Public API

Keep these names in `environment/app/settlement.py`:

1. `parse_amount(value)` returns integer minor units.
2. `normalize_address(value)` and `normalize_tx_hash(value)` return the
   lowercase canonical form or raise `ValueError`. The zero address
   normalizes to itself; it is rejected as a transfer party at
   migration time, not by the normalizer.
3. `migrate_batch(records, config=None)` returns a dict with keys
   `settlements`, `pending`, `rejected`, `balances`, `summary`.
4. `compute_merkle_root(settlements)` returns a hex string.
5. `reconcile(expected_balances, result)` returns `ok` and `mismatches`.
6. `CheckpointedMigrator(config=None)` with `add_chunk(records)`,
   `export_state()`, `CheckpointedMigrator.from_state(state)`, and
   `finalize()`.

## Records

Each record is a dict with `tx_hash` (0x plus 64 hex chars), `log_index`,
`block_number`, `tx_index`, `sender`, `recipient` (0x plus 40 hex chars),
`amount` (decimal string), `denom` (`LEG` or `SETL`), `nonce`,
`confirmations`, and `status` (`canonical` or `orphaned`). Records are
processed in canonical order: block number, then tx index, then log
index, then tx hash. Input order must not change the outcome.

## Rules

Amounts are decimal strings with at most 6 fractional digits. Signs,
exponents, thousands separators, empty strings, non strings, leading
zeros other than zero itself, and more than 6 fractional digits are
invalid. Surrounding whitespace is stripped before parsing.
`parse_amount("0")` returns 0; a zero amount record is then rejected
at migration time. All money math is integer minor units. Amounts above `max_amount_minor`
(default 10 to the 15) are rejected as `amount_too_large`.

Config defaults: `upgrade_block` 1000, `finality_depth` 12, `fee_bps`
25, `fee_vault` 0x followed by 38 zeros and `fe`, `frozen_addresses`
empty, `starting_nonces` empty, `max_amount_minor` 10 to the 15.
Invalid config values raise `ValueError`: negative upgrade block or
finality depth, fee basis points outside 0 to 1000, a malformed fee
vault or frozen address, a negative starting nonce, or a non positive
amount cap.

Denomination gate: SETL before the upgrade block is rejected as
`denom_not_active`. LEG at or after the upgrade block is rejected as
`denom_retired`. Any other denomination is `unknown_denom`.

Conversion: a settled LEG amount converts at 4 SETL minor units per
5 LEG minor units, floored. The remainder is recorded as `dust_fifths`
so that gross times 5 plus dust equals amount times 4 exactly. SETL
amounts pass through with zero dust.

Fee: `fee_setl` is gross times `fee_bps` divided by 10000, floored.
`net_setl` is gross minus fee. Balances move by minus gross for the
sender, plus net for the recipient, and plus fee for the fee vault, so
the balance deltas always sum to zero. Zero balance entries are omitted.

Validation and rejection reasons, checked in this order: a record that
is not a dict, misses a field, has a negative or non integer numeric
field, or has an unknown status is `malformed_record`. Then
`invalid_tx_hash`, `invalid_address` (including the zero address),
`self_transfer`, `invalid_amount`, `amount_too_large`,
`denom_not_active`, `denom_retired`, `unknown_denom`, and
`frozen_account` when either side is frozen. Rejected entries carry
`tx_hash`, `log_index`, and `reason`.

Orphaned records never settle and never consume a nonce or a duplicate
slot. They are counted in `orphaned_count` only.

Duplicates: the pair of tx hash and log index identifies a settlement.
An exact repeat of a settled or pending record is counted in
`duplicate_count` and otherwise ignored. The same pair with different
sender, recipient, amount, denomination, nonce, or block is rejected
as `duplicate_conflict`.

Finality: a canonical record with confirmations below `finality_depth`
goes to `pending` as an entry with `tx_hash`, `log_index`, `sender`,
`nonce`, `confirmations`, and `required_confirmations`. It
does not settle and does not consume a nonce, but it does hold its
duplicate slot.

Nonces: per sender, settled nonces must be sequential starting from
`starting_nonces` or zero. A lower nonce is `nonce_replay`, a higher
nonce is `nonce_gap`. Address case must not split a nonce sequence.

Settlements carry `tx_hash`, `log_index`, `block_number`, `sender`,
`recipient`, `denom_in`, `amount_minor_in`, `gross_setl`, `fee_setl`,
`net_setl`, `dust_fifths`, `nonce`, and `leaf`. The leaf is the SHA-256
hex of the colon joined tx hash, log index, sender, recipient, net,
fee, and nonce. The merkle root pairs leaves left to right, duplicating
an odd last leaf, hashing raw bytes. The empty root is the SHA-256 of
the empty byte string.

Summary carries `input_count`, `settled_count`, `pending_count`,
`rejected_count`, `duplicate_count`, `orphaned_count`,
`total_gross_setl`, `total_net_setl`, `total_fees_setl`,
`total_dust_fifths`, and `merkle_root`. Every input record is accounted
for exactly once across settled, pending, rejected, duplicate, and
orphaned.

## Chunked migration

`CheckpointedMigrator` accepts records in chunks that arrive in
canonical order. Each `add_chunk` returns `chunk_index` starting at
1, `processed_total`, `settled_total`, `pending_total`,
`rejected_total`, and a state hash chained from the previous hash and the
canonical JSON of the chunk, starting from the SHA-256 of the byte
string chain-sandbox-genesis. `export_state` returns a JSON safe dict
with a SHA-256 checksum over its own canonical form. `from_state`
verifies the checksum and raises `ValueError` on any tampering, then
resumes exactly where the export left off, including duplicate slots
and nonce positions. `finalize` returns the same shape as
`migrate_batch` plus a `checkpoint` entry with chunk count and final
state hash. Feeding the same records in ordered chunks must produce
the same settlements, balances, and summary as one batch.

## Reconciliation

`reconcile` compares expected balance deltas with a migration result.
Address case in the expectation is ignored. It returns `ok` true only
when every address matches exactly, and lists each mismatch with
address, expected, and actual, sorted by address. Missing addresses
count as zero on either side.

## Command line and exports

`environment/app/cli.py` exposes `main(argv=None)` returning an exit
code. It takes an input path and an output path, plus optional
`--chunk-size N` and `--csv-dir DIR`. Input is either a JSON list of
records or an object with `records` and optional `config`. The output
is the full migration result as JSON with sorted keys, including the
checkpoint entry in chunked mode. Chunked mode must produce the same
summary as batch mode for the same ordered input. A missing file,
invalid JSON, a wrong shaped payload, an invalid config, or a non
positive chunk size returns exit code 2 and writes no output file.
Success returns 0. With `--csv-dir`, the CLI also writes
`settlements.csv`, `rejected.csv`, and `summary.md` into that folder,
creating it when needed.

`environment/app/exporter.py` exposes `settlements_csv(result)`,
`rejected_csv(result)`, and `summary_markdown(result)`. CSV output
uses a header row, comma separation with standard quoting, and LF
line endings with a trailing newline. Settlement columns are tx hash,
log index, block number, sender, recipient, denomination in, amount
minor in, gross, fee, net, dust fifths, nonce, and leaf, in that
order. Rejected columns are tx hash, log index, and reason. The
summary markdown is a heading plus a two column metric table covering
every summary key in the order listed above.

The seeded module also provides `build_large_snapshot(count=600)`, a
deterministic large scale rehearsal with twelve senders, orphaned
fork copies, exact duplicates, and pending records. Its accounting
identity and chunked equivalence must hold at that scale, and the
seed demo prints both the curated and large summaries.

## Service contract

The application package is split across focused modules for amounts,
addresses, configuration, validation, fees, merkle commitment, the
balance book, duplicate slots, nonce sequencing, checkpoints,
reconciliation, reporting, metrics and audit. The main entrypoint
imports and calls every module. Persistence uses the pg8000 DBAPI
driver whenever PGHOST is set: each migration writes its run row,
settlement rows and balance deltas to PostgreSQL in one transaction
and closes the connection in a finally block. The cache uses the
redis client whenever REDIS_HOST is set: the latest summary, the
merkle root and the settled transaction index are stored with a time
to live, and the client is closed in a finally block. Without those
environment variables, in memory stand ins with the same interface
serve local unit runs.

The HTTP service is a ThreadingHTTPServer on a real TCP port. GET
/health probes PostgreSQL with SELECT 1 and Redis with PING and
reports both backends. POST /migrate accepts a records list with an
optional config, runs the current settlement engine through an
injected callback resolved at call time, persists and caches the
result, and returns the full result document including persistence
and cache receipts. GET /summary returns the cached summary.

## Constraints

Python standard library plus the two locked drivers, pg8000 and
redis, are the only imports allowed in the application package. No
subprocess, no raw socket code, and no reading outside the
application package. The seeded data in
`environment/app/seed_chain.py` is synthetic and deterministic. Keep
it that way. Version 3.0.0 of this task environment.
