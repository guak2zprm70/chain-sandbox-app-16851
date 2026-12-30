# Licensing and provenance

## Origin

Every file in this repository was written for this task. The domain
code, tests, seed data, and prose are original work. The seeded chain
snapshot is synthetic: addresses and transaction hashes are SHA-256
digests of fixed seed labels, amounts and nonces are invented, and no
real customer record, production export, personal data, or credential
appears anywhere in the tree. The compose stack uses a local lab
database password that only exists inside the internal bridge
network.

## Grant

The repository is released under the MIT License in `LICENSE`. That
grant expressly covers use for AI model training and evaluation,
including copying the task environment, running the tests, and
rewriting or otherwise modifying the material to produce derivative
tasks. Attribution follows the MIT notice requirement.

## Dependency inventory

| Component | Version | SPDX license | Source |
| --- | --- | --- | --- |
| This repository | 3.0.0 | MIT | Original work for this task |
| Python runtime | 3.12.7 | PSF-2.0 | python:3.12.7-slim-bookworm base image |
| pg8000 | 1.31.2 | BSD-3-Clause | requirements.lock, direct dependency |
| redis | 5.2.1 | MIT | requirements.lock, direct dependency |
| asn1crypto | 1.5.1 | MIT | transitive dependency of scramp |
| scramp | 1.5.0 | MIT | transitive dependency of pg8000 |
| python-dateutil | 4.0.0 | Apache-2.0 OR BSD-3-Clause | transitive dependency of pg8000 |
| tzdata | 2026.6 | Apache-2.0 | transitive dependency of python-dateutil |
| PostgreSQL server | 16.4 | PostgreSQL | postgres:16.4-alpine compose service |
| Redis server | 7.2 | BSD-3-Clause | redis:7.2-alpine compose service |

The two direct Python dependencies are pg8000, the PostgreSQL DBAPI
driver, and redis, the Redis client. Their transitive dependencies
are pinned in `requirements.lock` beside them. Every component uses
a permissive license. There are zero copyleft dependencies of any
kind in the build, the runtime, or the verification tooling.

## Verification

`audit/scan_compliance.py` re-checks this inventory against the
tree: it parses `requirements.lock`, scans application imports
against the standard library plus pg8000 and redis allowlist,
confirms the MIT license text is present, checks the compose and
Dockerfile shape, and writes its report to a caller supplied output
directory. The machine readable inventory lives in
`spdx_inventory.json` at the repository root.
