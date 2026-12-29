"""Legacy migration command line entrypoint.

Reads a snapshot JSON file and writes a result JSON file. Chunked
mode and export outputs predate the upgrade contract.
"""

import argparse
import json
import sys
from pathlib import Path

from .settlement import migrate_batch


def main(argv=None):
    parser = argparse.ArgumentParser(prog="chain-migrate")
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--chunk-size", type=int, default=None)
    parser.add_argument("--csv-dir", default=None)
    args = parser.parse_args(argv)
    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        records = payload.get("records", [])
        config = payload.get("config")
    else:
        records = payload
        config = None
    result = migrate_batch(records, config)
    Path(args.output).write_text(
        json.dumps(result["summary"], indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
