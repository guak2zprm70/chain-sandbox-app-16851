#!/usr/bin/env python3
"""Full local verification in temporary clean rooms.

Steps: compliance scan, starter failure proof, reference and
alternative patch suites, milestone replay and checkpoint scripts,
negative controls and mutation testing. Live PostgreSQL, Redis and
HTTP checks run through the compose verify service instead, since
they need the backing containers.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(command, cwd=ROOT):
    print("+ " + " ".join(str(part) for part in command))
    result = subprocess.run(command, cwd=cwd, capture_output=True,
                            text=True, timeout=600)
    output = (result.stdout or "") + (result.stderr or "")
    for line in output.strip().splitlines()[-6:]:
        print("  " + line)
    return result.returncode, output


def clean_copy(base, name):
    work = Path(base) / name
    shutil.copytree(
        ROOT, work,
        ignore=shutil.ignore_patterns(".git", "__pycache__",
                                      ".pytest_cache"))
    return work


def apply_patch(work, patch_name):
    code, _ = run([sys.executable, "-B",
                   str(ROOT / "solution" / "apply_patch.py"),
                   str(work), str(work / "solution" / patch_name)])
    return code == 0


def suite(work):
    return run([sys.executable, "-B", "-m", "unittest", "discover",
                "-s", "tests"], cwd=work)


def main():
    failures = []
    with tempfile.TemporaryDirectory() as base:
        code, _ = run([sys.executable, "-B",
                       str(ROOT / "audit" / "scan_compliance.py"),
                       "--out-dir", str(Path(base) / "compliance")])
        if code != 0:
            failures.append("compliance")
        code, _ = run([sys.executable, "-B",
                       str(ROOT / "audit" / "verify_milestones.py")])
        if code != 0:
            failures.append("milestones_structure")

        starter = clean_copy(base, "starter")
        code, output = suite(starter)
        print(f"starter suite exit={code} (failure expected)")
        if code == 0:
            failures.append("starter_unexpectedly_passed")

        reference = clean_copy(base, "reference")
        if not apply_patch(reference, "reference.patch"):
            failures.append("reference_patch_apply")
        else:
            code, _ = suite(reference)
            if code != 0:
                failures.append("reference_suite")
            code, _ = run([sys.executable, "-B",
                           str(reference / "audit" /
                               "replay_milestones.py")],
                          cwd=reference)
            if code != 0:
                failures.append("milestone_replay")
            for folder in ("m1", "m2", "m3", "m4"):
                code, _ = run(["sh", str(reference / "checkpoints" /
                                         folder / "verify.sh")],
                              cwd=reference)
                if code != 0:
                    failures.append(f"checkpoint_{folder}")

        alternative = clean_copy(base, "alternative")
        if not apply_patch(alternative, "alt_impl.patch"):
            failures.append("alt_patch_apply")
        else:
            code, _ = suite(alternative)
            if code != 0:
                failures.append("alt_suite")

        code, _ = run([sys.executable, "-B",
                       str(ROOT / "audit" / "run_negative_controls.py"),
                       "--out-dir", str(Path(base) / "negative")])
        if code != 0:
            failures.append("negative_controls")
        code, _ = run([sys.executable, "-B",
                       str(ROOT / "audit" / "run_mutants.py"),
                       "--out-dir", str(Path(base) / "mutants")])
        if code != 0:
            failures.append("mutants")

    if failures:
        print("VERIFY_FAIL " + ",".join(failures))
        return 1
    print("VERIFY_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
