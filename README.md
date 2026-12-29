# chain-sandbox-app

Single command offline container build, then a clean room run:

    docker compose build --no-cache
    docker compose run --rm app
    docker compose run --rm verifier
    docker compose down -v --remove-orphans

This repository is a Harbor task environment for a blockchain
settlement large scale migration and upgrade. The legacy chain settles
in LEG before the upgrade block and in SETL from the upgrade block
onward. The solver rewrites the starter importer in
`environment/app/settlement.py`, plus the CLI in `environment/app/cli.py`
and exports in `environment/app/exporter.py`, so conversion, fees,
finality, replay protection, duplicate handling, frozen accounts,
merkle commitment, chunked checkpoints, reconciliation, and
operational exports all hold exactly in integer minor units. A
600 record large scale snapshot rehearses the same rules at volume.

Layout, in runbook order:

1. `instruction.md` is the task contract given to the solver.
2. `environment/` is the only solve surface. The app compose service
   builds the solve stage, which contains nothing else, mounts the
   folder read only, and runs with no network.
3. `tests/` holds the behavior suite and the anti cheat suite. The
   unmodified starter fails the behavior suite.
4. `solution/` holds the reference patch, a second distinct
   implementation patch, `solve.sh`, and `apply_patch.py`, a standard
   library only unified diff applier. Both patches pass the full
   suite in clean copies.
5. `milestones/` and `checkpoints/` hold the M1 to M4 dependency graph,
   the timing trace, and one checkpoint folder per milestone.
6. `eval_logs/` holds the verification entrypoint, mutation and
   negative control runners, milestone replay, license scan, model
   trial record, and the real logs those tools produced.
7. `docs/architecture.md` maps the pipeline, gate ordering, and
   milestone dependency shape.
8. `SHA256SUMS` at the root covers every tracked file except itself.
   Check it with `sha256sum -c SHA256SUMS`.

Local verification without Docker:

    bash eval_logs/run_verify.sh

The verifier copies the tree into temporary clean rooms, proves the
starter fails, applies each patch in its own copy, replays the
milestones, runs negative controls and mutation testing, scans
licensing, and rebuilds the checksum manifest. It needs only Python
3.12: patch application uses the standard library applier in
`solution/apply_patch.py`, so the slim verifier image needs no
external version control or patch binary. Pinned versions: Python
3.12.7 base image, zero
third party packages. Teardown after a container run is the compose
down command at the top, which removes containers, volumes, and
orphans in one step.

All seeded data is synthetic and deterministic, derived from a fixed
seed with SHA-256. Provenance and licensing live in `LICENSING.md`.
