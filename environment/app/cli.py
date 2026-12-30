"""Legacy migration command line entrypoint.

Reads a snapshot JSON file and writes a result JSON file. Chunked
mode and export outputs predate the upgrade contract, while the
argument surface already matches the documented runbook.
"""

import argparse
import json
import sys
from pathlib import Path

from .settlement import migrate_batch


def build_parser():
    parser = argparse.ArgumentParser(prog="chain-migrate")
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--chunk-size", type=int, default=None)
    parser.add_argument("--csv-dir", default=None)
    return parser


def load_payload(path):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        return payload.get("records", []), payload.get("config")
    return payload, None


def main(argv=None):
    args = build_parser().parse_args(argv)
    records, config = load_payload(args.input)
    result = migrate_batch(records, config)
    Path(args.output).write_text(
        json.dumps(result["summary"], indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
