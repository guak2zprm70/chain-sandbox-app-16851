#!/bin/sh
# Milestone M4 checkpoint verification (m4_chunked_resume).
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TMP_OUT="$(mktemp)"
python3 -B "$ROOT/checkpoints/m4/check.py" > "$TMP_OUT" 2>&1
STATUS=$?
cat "$TMP_OUT"
rm -f "$TMP_OUT"
if [ "$STATUS" -ne 0 ]; then
  echo "M4 checkpoint verification failed" >&2
  exit 1
fi
echo "M4 checkpoint verification passed"
