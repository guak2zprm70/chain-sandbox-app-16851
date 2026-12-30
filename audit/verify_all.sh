#!/bin/sh
# Full local verification entrypoint. Exit codes are never piped.
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP_OUT="$(mktemp)"
python3 -B "$ROOT/audit/verify_all.py" > "$TMP_OUT" 2>&1
STATUS=$?
cat "$TMP_OUT"
rm -f "$TMP_OUT"
if [ "$STATUS" -ne 0 ]; then
  echo "verify_all failed" >&2
  exit 1
fi
echo "verify_all passed"
