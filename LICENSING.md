# Licensing and provenance

## Origin

Every file in this repository was written for this task. The domain
code, tests, seed data, and prose are original work. The seeded chain
snapshot is synthetic: addresses and transaction hashes are SHA-256
digests of fixed seed labels, amounts and nonces are invented, and no
real customer record, production export, personal data, or credential
appears anywhere in the tree.

## Grant

The repository is released under the MIT License in `LICENSE`. That
grant expressly covers use for AI model training and evaluation,
including copying the task environment, running the tests, and
rewriting or otherwise modifying the material to produce derivative
tasks. Attribution follows the MIT notice requirement.

## Dependency inventory

| Component | Version | SPDX license | Source |
| --- | --- | --- | --- |
| This repository | 1.0.0 | MIT | Original work for this task |
| Python runtime | 3.12.7 | PSF-2.0 | python:3.12.7-slim-bookworm base image |
| Python standard library modules | 3.12.7 | PSF-2.0 | hashlib, json, re, decimal, unittest, pathlib, argparse, csv, io, subprocess in eval tooling only |

There are zero third party Python packages. `environment/requirements.txt`
contains comments only, so the container build installs nothing and the
runtime works fully offline. There are zero copyleft dependencies of
any kind in the build, the runtime, or the verification tooling.

## Verification

`eval_logs/scan_licenses.py` re-checks this inventory against the tree:
it parses the requirements file, scans application imports against a
standard library allowlist, confirms the MIT license text is present,
and writes `eval_logs/spdx_inventory.json`. The scan runs as part of
`eval_logs/run_verify.sh`.
