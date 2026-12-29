#!/usr/bin/env bash
# Apply the reference implementation to a clean checkout.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
git apply solution/reference.patch
echo "reference patch applied"
