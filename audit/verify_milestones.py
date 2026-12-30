#!/usr/bin/env python3
"""Structural check of the milestone graph and checkpoints."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text(
        encoding="utf-8"))
    milestones = dag["milestones"]
    ids = [item["id"] for item in milestones]
    problems = []
    if ids != ["M1", "M2", "M3", "M4"]:
        problems.append(f"unexpected milestone ids {ids}")
    expected_dirs = ["checkpoints/m1", "checkpoints/m2",
                     "checkpoints/m3", "checkpoints/m4"]
    checkpoint_dirs = [item.get("checkpoint") for item in milestones]
    if checkpoint_dirs != expected_dirs:
        problems.append(f"unexpected checkpoint values {checkpoint_dirs}")
    seen = set()
    for item in milestones:
        for dep in item["depends_on"]:
            if dep not in seen:
                problems.append(f"{item['id']} depends on later {dep}")
        seen.add(item["id"])
        folder = ROOT / item["checkpoint"]
        for name in ("checkpoint.json", "README.md", "check.py",
                     "verify.sh"):
            if not (folder / name).is_file():
                problems.append(f"missing {item['checkpoint']}/{name}")
        script = (folder / "verify.sh").read_text(encoding="utf-8")
        if "export PYTHONDONTWRITEBYTECODE=1" not in script:
            problems.append(f"{item['checkpoint']} verify.sh env export")
        if "python3 -B" not in script:
            problems.append(f"{item['checkpoint']} verify.sh python3 -B")
        if "| tail" in script or "| head" in script:
            problems.append(f"{item['checkpoint']} verify.sh pipe")
    edges = dag.get("edges", [])
    for source, target in edges:
        if ids.index(source) >= ids.index(target):
            problems.append(f"edge {source} to {target} is not forward")
    if problems:
        for problem in problems:
            print(f"problem: {problem}")
        print("MILESTONES_FAIL")
        return 1
    print("milestones=4 dag_acyclic=true checkpoints=4")
    print("MILESTONES_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
