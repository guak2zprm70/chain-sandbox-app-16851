# Model trial report

Two isolated trials were run in this sandbox before delivery. Both
received only `instruction.md` and the `environment/` folder. Tests,
solution patches, checkpoints, milestones, and eval logs were not
copied, and no network was used. Machine readable records with
timestamps and measured wait time are in
`eval_logs/model_trial_log.jsonl`. Token counts are recorded as null
because the sandbox harness does not expose them, rather than
estimated.

Trial 1 was a clean room probe of the starter engine. The seeded
demo and a migration probe exited 0 in a measured 90 ms. The probe is
diagnostic: the starter settled all 11 seeded records with zero fees,
zero dust, and the empty merkle root, where the contract requires 6
settled, 1 pending, 1 duplicate, 1 orphaned, and 2 rejected.

Trial 2 was a full isolated implementation attempt by a separate
agent working only from the instruction and the starter environment,
timed at 87 seconds wall clock. It rewrote `settlement.py`, `cli.py`,
and `exporter.py`, and its seeded demo summaries matched the
reference exactly for both the curated snapshot and the 600 record
large snapshot, including both merkle roots. Scored afterwards by
copying the trial application into a clean tree with the behavior
suite, it passed 56 of 58 tests. The two misses were both
instruction ambiguities at trial time: whether `parse_amount`
itself rejects zero, and whether leading zero amounts are invalid.
Both points, plus the pending entry shape, the `add_chunk` return
keys, and zero address normalization, were clarified in
`instruction.md` after the trial, which is the trial doing its job.

Honest limitation: the trial agent is from the same builder family
as the task author, so this is an isolation and ambiguity check, not
an independent benchmark of an unrelated model, and 87 seconds is
far below the multi hour horizon the milestones estimate for a human
or agent solver working without the reference design in context.
Scoring of the reference and alternative implementations happens
separately in `eval_logs/run_verify.sh`, which applies each patch in
its own clean copy and runs the full behavior suite. The starter
failing that suite is recorded in `eval_logs/unmodified_fail.txt`.
