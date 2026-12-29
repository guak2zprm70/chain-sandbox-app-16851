#!/usr/bin/env python3
"""SPDX and dependency scan for the offline container build."""

import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STDLIB_ALLOWLIST = {
    "hashlib", "json", "re", "decimal", "pathlib", "subprocess", "sys", "argparse", "csv", "io",
    "shutil", "tempfile", "time", "ast", "unittest",
}
COPYLEFT_MARKERS = ("GPL-2", "GPL-3", "AGPL", "LGPL", "MPL-2",
                    "psycopg2", "mysqlclient", "certifi")


def main():
    problems = []
    requirements = (ROOT / "environment" / "requirements.txt").read_text(
        encoding="utf-8")
    packages = [line.strip() for line in requirements.splitlines()
                if line.strip() and not line.strip().startswith("#")]
    if packages:
        problems.append(f"unexpected third party packages: {packages}")
    imports = set()
    for path in sorted((ROOT / "environment" / "app").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0]
                               for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.level == 0:
                    imports.add(node.module.split(".")[0])
    outside = sorted(imports - STDLIB_ALLOWLIST)
    if outside:
        problems.append(f"non allowlisted imports: {outside}")
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    if "MIT License" not in license_text:
        problems.append("LICENSE is not MIT")
    licensing = (ROOT / "LICENSING.md").read_text(encoding="utf-8")
    for needle in ("MIT", "PSF-2.0", "training and evaluation"):
        if needle not in licensing:
            problems.append(f"LICENSING.md missing {needle}")
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    if "python:3.12.7-slim-bookworm" not in dockerfile:
        problems.append("base image is not pinned to 3.12.7")
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.suffix not in (".py", ".txt", ".md", ".yml", ".yaml",
                               ".json", ".sh"):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for marker in COPYLEFT_MARKERS:
            if marker in text and path.name != "scan_licenses.py":
                problems.append(f"{path.relative_to(ROOT)} mentions {marker}")
    inventory = {
        "components": [
            {"name": "chain-sandbox-app", "version": "1.0.0",
             "spdx": "MIT", "source": "original work for this task"},
            {"name": "python", "version": "3.12.7", "spdx": "PSF-2.0",
             "source": "python:3.12.7-slim-bookworm"},
        ],
        "third_party_packages": packages,
        "application_imports": sorted(imports),
        "copyleft_dependencies": [],
        "problems": problems,
    }
    (ROOT / "eval_logs" / "spdx_inventory.json").write_text(
        json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
    lines = [
        f"third_party_packages={len(packages)}",
        f"application_imports={','.join(sorted(imports))}",
        "copyleft_dependencies=0",
        f"problems={len(problems)}",
    ] + [f"problem: {item}" for item in problems]
    (ROOT / "eval_logs" / "compliance_scan.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
