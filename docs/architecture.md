# Architecture and interdependencies

## Data flow

Records enter through one canonical ordering gate, then a fixed
validation pipeline, then exactly one of five terminal buckets:
settled, pending, rejected, duplicate, or orphaned. The accounting
identity across those buckets is asserted by the behavior suite, so a
record cannot vanish or double count when rules interact.

    records
      canonical order by block, tx index, log index, hash
      malformed, hash, address, self transfer, amount checks
      denomination gate against the upgrade block
      frozen counterparty check
      orphaned fork exclusion
      duplicate slot check with payload fingerprint
      finality gate into pending
      per sender nonce sequence check
      conversion, fee, balance deltas, merkle leaf

## Why the order matters

Each gate depends on the ones before it. Orphaned records are
excluded before the duplicate slot is claimed, so the canonical copy
of a forked transfer can still settle. Pending records claim the
duplicate slot but not the nonce, so a replay of an unfinalized
transfer is a duplicate while the next nonce from that sender is a
gap. Frozen and denomination rejections happen before either slot is
claimed, so a corrected resubmission in a later batch is not blocked
by the rejected attempt. Conversion dust, fee flooring, and balance
deltas are computed in one place from the same gross figure, which
keeps gross equals net plus fee and the balance sum at zero even for
amounts of a few minor units.

## Chunked migration and resume

The chunked migrator wraps the same engine, so batch and chunked runs
cannot drift apart. A 2000 record equivalence case in the behavior
suite feeds 8 chunks of 250 and compares settlements, balances, and
summary against the single batch result. Each chunk extends a hash
chain over its canonical JSON, and the exported state carries the
duplicate slots, nonce positions, settlements, pending and rejected
lists, balances, and counters under a SHA-256 checksum. Tampering
with any field fails resume. This mirrors a real large scale
migration: the snapshot is processed in bounded chunks, a crash
resumes from the last checkpoint, and replaying an already processed
chunk is caught by the duplicate guard instead of double settling.

## Difficulty shape

The four milestones are ordered by dependency, not by file. M1 locks
parsing and conversion arithmetic. M2 adds finality, orphan, and
duplicate semantics that interact with M1 amounts. M3 adds nonce
sequencing and the remaining gates, which only make sense once
pending and duplicate behaviour is fixed. M4 wraps the whole engine
in checkpointed chunks and reconciliation, so any earlier shortcut
surfaces as a resume or balance mismatch. Estimated solver effort is
9 plus 8 plus 8 plus 10 hours across the milestones. The starter
engine is deliberately plausible: it settles the seeded snapshot
without crashing, so the solver must read the contract rather than
chase stack traces, and 41 of the 58 behavior tests fail on it for
semantic reasons.

## Failure modes covered

Float rounding at large magnitudes, exponent and separator amount
forms, mixed case addresses splitting a nonce sequence, zero address
and self transfers, denomination use on the wrong side of the
upgrade block, frozen counterparties, fork records claiming duplicate
slots, unfinalized records consuming nonces, duplicate payloads with
a moved block, nonce replay and gaps, fee and dust flooring at tiny
amounts, odd leaf merkle pairing, checkpoint tampering, and
reconciliation drift on missing or extra addresses. Each mode has a
dedicated behavior case, and the mutation runner proves the suite
notices single edit regressions in each rule.
