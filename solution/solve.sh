#!/bin/sh
# Apply the reference implementation to a clean checkout.
# Set ALT=1 to apply the alternative implementation instead.
set -eu
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [ "${ALT:-0}" = "1" ]; then
  PATCH="$ROOT/solution/alt_impl.patch"
  LABEL="alt_impl"
else
  PATCH="$ROOT/solution/reference.patch"
  LABEL="reference"
fi
python3 -B "$ROOT/solution/apply_patch.py" "$ROOT" "$PATCH"
echo "$LABEL patch applied"
