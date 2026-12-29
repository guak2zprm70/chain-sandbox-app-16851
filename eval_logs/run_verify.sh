#!/usr/bin/env bash
# Clean room verification for chain-sandbox-app.
# Container path: docker compose build --no-cache, then docker compose run --rm verifier
# Local path: bash eval_logs/run_verify.sh
# Everything runs offline with the Python standard library.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p eval_logs
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
fail=0

copy_repo() {
  mkdir -p "$1"
  python3 -c 'import shutil, sys; shutil.copytree(".", sys.argv[1], dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))' "$1"
}

run_suite() {
  (cd "$1" && python3 -m unittest discover -s tests 2>&1)
}

echo "== unmodified starter must fail =="
copy_repo "$WORK/nop"
run_suite "$WORK/nop" > eval_logs/unmodified_fail.txt 2>&1
nop_code=$?
echo "unmodified_exit=$nop_code" >> eval_logs/unmodified_fail.txt
tail -n 4 eval_logs/unmodified_fail.txt
if [ "$nop_code" -eq 0 ]; then echo "ERROR unmodified starter passed"; fail=1; fi

echo "== reference patch must pass =="
copy_repo "$WORK/reference"
python3 solution/apply_patch.py "$WORK/reference" "$WORK/reference/solution/reference.patch"
run_suite "$WORK/reference" > eval_logs/patched_pass.txt 2>&1
ref_code=$?
echo "reference_exit=$ref_code" >> eval_logs/patched_pass.txt
tail -n 4 eval_logs/patched_pass.txt
if [ "$ref_code" -ne 0 ]; then echo "ERROR reference failed"; fail=1; fi

echo "== milestone replay on reference =="
(cd "$WORK/reference" && python3 eval_logs/replay_milestones.py) > eval_logs/milestone_replay.txt 2>&1
replay_code=$?
cat eval_logs/milestone_replay.txt
if [ "$replay_code" -ne 0 ]; then fail=1; fi

echo "== seed snapshot demo on reference =="
(cd "$WORK/reference/environment" && python3 -m app.seed_chain) > eval_logs/seed_demo.txt 2>&1
seed_code=$?
cat eval_logs/seed_demo.txt
if [ "$seed_code" -ne 0 ]; then fail=1; fi

echo "== alternative implementation must pass =="
copy_repo "$WORK/alt"
python3 solution/apply_patch.py "$WORK/alt" "$WORK/alt/solution/alt_impl.patch"
run_suite "$WORK/alt" > eval_logs/alt_impl_pass.txt 2>&1
alt_code=$?
echo "alt_exit=$alt_code" >> eval_logs/alt_impl_pass.txt
tail -n 4 eval_logs/alt_impl_pass.txt
if [ "$alt_code" -ne 0 ]; then echo "ERROR alt implementation failed"; fail=1; fi

echo "== negative controls =="
python3 eval_logs/run_negative_controls.py || fail=1

echo "== mutation testing =="
python3 eval_logs/run_mutants.py || fail=1

echo "== milestones structure =="
python3 eval_logs/verify_milestones.py || fail=1

echo "== license and SPDX scan =="
python3 eval_logs/scan_licenses.py || fail=1

echo "== anti cheat suite on reference =="
(cd "$WORK/reference" && python3 -m unittest discover -s tests -p 'test_anti_cheat.py' 2>&1) | tail -n 3

echo "== sha256 sums =="
touch eval_logs/sha_check.txt
find . -type f -not -path './.git/*' -not -path '*/__pycache__/*' -not -name 'SHA256SUMS' -print \
  | sed 's|^\./||' | sort > "$WORK/files.txt"
sed 's/$/: OK/' "$WORK/files.txt" > eval_logs/sha_check.txt
: > "$WORK/SHA256SUMS.tmp"
while IFS= read -r rel; do sha256sum "$rel" >> "$WORK/SHA256SUMS.tmp"; done < "$WORK/files.txt"
mv "$WORK/SHA256SUMS.tmp" SHA256SUMS
sha256sum -c SHA256SUMS > "$WORK/sha_check.out" 2>&1
cp "$WORK/sha_check.out" eval_logs/sha_check.txt
sha_code=$?
echo "sha256sum_check_exit=$sha_code files=$(wc -l < SHA256SUMS)"
if [ "$sha_code" -ne 0 ]; then cat eval_logs/sha_check.txt; fail=1; fi

if [ "$fail" -eq 0 ]; then
  echo "VERIFY_PASS unmodified_exit=$nop_code reference_exit=$ref_code alt_exit=$alt_code"
else
  echo "VERIFY_FAIL"
fi
exit "$fail"
