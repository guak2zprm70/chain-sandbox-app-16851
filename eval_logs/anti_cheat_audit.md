# Anti cheat audit

Scope checked before delivery, all inside this sandbox.

The solve surface is `environment/` only. In `docker-compose.yml` the
app service builds the Dockerfile solve stage, which copies nothing
but `environment/`, mounts that folder read only, and runs with
`network_mode: none`. Tests, solution patches, checkpoints, and eval
logs exist only in the verifier stage. The verifier also runs with no
network.

`tests/test_anti_cheat.py` scans the application sources and fails
when the app imports network or process escape modules, references
the test suite or either patch, hardcodes test only literals, loses
the fixed seed, or contains secret shaped strings.

`eval_logs/run_negative_controls.py` proves the behavior suite
rejects six shortcut variants: skipping the finality gate, skipping
the duplicate guard, float amount parsing, ignoring frozen accounts,
skipping denomination conversion, and a hardcoded empty merkle root.
Real outcomes are recorded in `eval_logs/negative_suite.txt` by the
script itself.

`eval_logs/run_mutants.py` applies 32 single edit semantic mutants
to a clean reference copy and records killed or survived per mutant
in `eval_logs/mutation_report.json`. No mutant result is hand
written.

Residual risk: a solver could special case the seeded snapshot
addresses. The behavior suite therefore builds its own records with
unrelated addresses and hashes for every gate, boundary, and error
reason, so seeded snapshot memorisation alone cannot pass. Chunked
state tampering, duplicate conflicts, and nonce gaps are each covered
by dedicated cases rather than summary level checks.
