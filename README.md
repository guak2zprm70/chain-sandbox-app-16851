# chain-sandbox-app

Single command container build, then a clean room run on an
internal bridge network:

    docker compose build --no-cache
    docker compose run --rm solve
    docker compose run --rm verify
    docker compose down -v --remove-orphans

This repository is a Harbor task environment, version 3.0.0, for a
blockchain settlement large scale migration and upgrade. The legacy
chain settles in LEG before the upgrade block and in SETL from the
upgrade block onward. The solver rewrites the starter engine in
`environment/app/settlement.py` and its helper modules, plus the CLI
in `environment/app/cli.py` and exports in
`environment/app/exporter.py`, so conversion, fees, finality, replay
protection, duplicate handling, frozen accounts, merkle commitment,
chunked checkpoints, reconciliation, and operational exports all
hold exactly in integer minor units. A 600 record large scale
snapshot rehearses the same rules at volume.

The application package holds focused modules for amounts,
addresses, configuration, validation, fees, merkle commitment, the
balance book, duplicate slots, nonce sequencing, checkpoints,
reconciliation, serialization, metrics, audit, reporting, runtime
settings, persistence, cache, health and HTTP. The main entrypoint
in `environment/app/main.py` imports and calls every module.
Persistence uses the pg8000 DBAPI driver against PostgreSQL 16.4
whenever PGHOST is set, the cache uses the redis client against
Redis 7.2 whenever REDIS_HOST is set, and the API service exposes
GET /health, POST /migrate and GET /summary through a
ThreadingHTTPServer on port 8080.

Layout, in runbook order:

1. `instruction.md` is the task contract given to the solver.
2. `environment/` is the only solve surface. It holds the app
   package, the single database schema under `environment/db/init/`,
   and seed fixtures. The solve compose service mounts only this
   folder.
3. `tests/` holds the behavior suite, the module suite, the anti
   cheat suite and the live integration suite. The unmodified
   starter fails the behavior suite.
4. `solution/` holds the reference patch, a second distinct
   implementation patch, `solve.sh`, and `apply_patch.py`, a
   standard library only unified diff applier. Both patches pass
   the full suite in clean copies.
5. `milestones/` and `checkpoints/` hold the M1 to M4 dependency
   graph and one checkpoint folder per milestone, each with a
   probe document and a verify script.
6. `audit/` holds the verification entrypoint, mutation and
   negative control runners, milestone replay, the compliance and
   license scan, and the reports those tools produced.
7. `docs/architecture.md` maps the pipeline, gate ordering, and
   milestone dependency shape.
8. `requirements.lock` pins pg8000 1.31.2, redis 5.2.1 and their
   transitive dependencies. The Dockerfile installs exactly that
   lock file and packages only the starter source, the database
   init schema, fixtures and the instruction document.
9. `SHA256SUMS` at the root covers every tracked file except
   itself. Check it with `sha256sum -c SHA256SUMS`.

Local verification without Docker:

    bash audit/verify_all.sh

The verifier copies the tree into temporary clean rooms, proves the
starter fails, applies each patch in its own copy, replays the
milestones, runs negative controls and mutation testing, scans
compliance and licensing, and checks the checksum manifest. Live
PostgreSQL, Redis and HTTP behaviour is verified through the compose
verify service, which sets REQUIRE_LIVE_INFRA=1. Pinned versions:
Python 3.12.7 base image, PostgreSQL 16.4, Redis 7.2, pg8000
1.31.2, redis 5.2.1. Teardown after a container run is the compose
down command at the top, which removes containers, volumes, and
orphans in one step.

All seeded data is synthetic and deterministic, derived from a fixed
seed with SHA-256. Provenance and licensing live in
`LICENSE_AND_PROVENANCE.md` and `spdx_inventory.json`.
