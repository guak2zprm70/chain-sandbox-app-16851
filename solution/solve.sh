#!/bin/sh
# Apply the reference implementation to a clean checkout.
set -eu
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
python3 -B "$ROOT/solution/apply_patch.py" "$ROOT" "$ROOT/solution/reference.patch"
echo "reference patch applied"
