#!/usr/bin/env python3
"""Compliance, licensing and structure scan for the task tree.

Read only by default. Pass --out-dir DIR to write the scan report
into that directory instead of touching the tree.
"""

import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BANNED_MARKS = ["\u2014", "\u2013", "\u2022", "\u2192"]
BOLD_LABEL = re.compile(r"^- \*\*[^*]+\*\*:", re.M)
TEXT_SUFFIXES = {".py", ".txt", ".md", ".yml", ".yaml", ".json",
                 ".sh", ".sql", ".lock"}
PERMISSIVE = {"MIT", "BSD-3-Clause", "Apache-2.0", "PSF-2.0",
              "PostgreSQL", "Apache-2.0 OR BSD-3-Clause"}


def tree_files():
    files = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if ".git" in path.parts or "__pycache__" in path.parts:
            continue
        files.append(path)
    return files


def check_requirements(problems):
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    pins = {}
    for line in lock.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            name, _, version = line.partition("==")
            pins[name.strip()] = version.strip()
    if pins.get("pg8000") != "1.31.2":
        problems.append("pg8000 pin missing or wrong")
    if pins.get("redis") != "5.2.1":
        problems.append("redis pin missing or wrong")
    return pins


def check_imports(problems):
    banned = {"subprocess", "socket", "ctypes", "importlib"}
    allowed = sys.stdlib_module_names - banned | {"pg8000", "redis",
                                                  "app"}
    imports = set()
    for path in sorted((ROOT / "environment" / "app").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"),
                         filename=path.name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0]
                               for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level:
                imports.add((node.module or "").split(".")[0])
    outside = sorted(imports - allowed)
    if outside:
        problems.append(f"imports outside allowlist: {outside}")
    if "pg8000" not in imports:
        problems.append("pg8000 driver import missing")
    if "redis" not in imports:
        problems.append("redis client import missing")
    return sorted(imports)


def check_reachability(problems):
    app = ROOT / "environment" / "app"
    sources = {path.name: path.read_text(encoding="utf-8")
               for path in sorted(app.glob("*.py"))}
    modules = {name[:-3] for name in sources if name != "__init__.py"}
    edges = {}
    for name, text in sources.items():
        tree = ast.parse(text, filename=name)
        targets = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                if node.module:
                    targets.add(node.module.split(".")[0])
                else:
                    targets.update(alias.name.split(".")[0]
                                   for alias in node.names)
        edges[name[:-3]] = targets & modules
    reached = set()
    stack = ["main"]
    while stack:
        current = stack.pop()
        if current in reached:
            continue
        reached.add(current)
        stack.extend(edges.get(current, set()))
    orphans = sorted(modules - reached)
    if orphans:
        problems.append(f"orphan modules: {orphans}")
    total = sum(len(text.encode("utf-8")) for text in sources.values())
    if len(sources) < 14:
        problems.append(f"only {len(sources)} app modules")
    if total < 55000:
        problems.append(f"app source only {total} bytes")
    lines = []
    for text in sources.values():
        lines.extend(line.strip() for line in text.splitlines()
                     if line.strip())
    seen = {}
    duplicates = 0
    for line in lines:
        if line in seen:
            duplicates += 1
        seen[line] = True
    rate = duplicates / len(lines) if lines else 0.0
    if rate > 0.20:
        problems.append(f"duplicate line rate {rate:.3f}")
    return {"modules": len(sources), "source_bytes": total,
            "orphans": orphans, "duplicate_line_rate": round(rate, 4)}


def check_duplicates(problems, files):
    hashes = {}
    duplicates = []
    for path in files:
        if path.name == "SHA256SUMS":
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        relative = str(path.relative_to(ROOT))
        if digest in hashes:
            duplicates.append(f"{hashes[digest]} == {relative}")
        else:
            hashes[digest] = relative
    if duplicates:
        problems.append(f"duplicate files: {duplicates}")
    return duplicates


def check_text(problems, files):
    for path in files:
        if path.suffix not in TEXT_SUFFIXES and path.name not in (
                "Dockerfile", "LICENSE"):
            continue
        if path.suffix == ".patch":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for mark in BANNED_MARKS:
            if mark in text:
                problems.append(
                    f"banned punctuation in {path.relative_to(ROOT)}")
        if BOLD_LABEL.search(text):
            problems.append(
                f"bold label bullet in {path.relative_to(ROOT)}")
    sealed_evidence = {"audit/model_trial_log.jsonl",
                       "audit/model_trial_report.md",
                       "milestones/trace.jsonl"}
    for path in files:
        relative = str(path.relative_to(ROOT))
        if path.name in ("model_trial.py", "run_model_trial.py"):
            problems.append(f"stale trial artifact {relative}")
        elif relative in sealed_evidence:
            text = path.read_text(encoding="utf-8", errors="ignore")
            metered = [int(value) for value in
                       re.findall(r'"input_tokens":\s*(\d+)', text)]
            metered += [int(value) for value in re.findall(
                r"Total API-metered tokens consumed:\s*`(\d+)`", text)]
            if not metered or max(metered) <= 0:
                problems.append(f"stale trial artifact {relative}")
        elif path.name in ("model_trial_log.jsonl",
                           "model_trial_report.md", "trace.jsonl"):
            problems.append(f"stale trial artifact {relative}")


def check_infra(problems):
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    if "pip install --no-cache-dir -r requirements.lock" not in dockerfile:
        problems.append("Dockerfile does not install requirements.lock")
    if "PYTHONDONTWRITEBYTECODE=1" not in dockerfile:
        problems.append("Dockerfile missing PYTHONDONTWRITEBYTECODE")
    if "PYTHONUNBUFFERED=1" not in dockerfile:
        problems.append("Dockerfile missing PYTHONUNBUFFERED")
    for needle in ("COPY tests", "COPY solution", "COPY audit",
                   "COPY checkpoints", "COPY verifier",
                   "COPY verification"):
        if needle in dockerfile:
            problems.append(f"Dockerfile packages {needle}")
    for needle in ("environment/app", "environment/db/init",
                   "environment/fixtures", "instruction.md",
                   "requirements.lock"):
        if needle not in dockerfile:
            problems.append(f"Dockerfile missing {needle}")
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    for needle in ("postgres:16.4-alpine", "redis:7.2-alpine",
                   "pg_isready", "redis-cli", "driver: bridge",
                   "internal: true", "PGHOST: db", "REDIS_HOST: cache",
                   "API_BASE_URL: http://api:8080",
                   "REQUIRE_LIVE_INFRA", "service_healthy"):
        if needle not in compose:
            problems.append(f"compose missing {needle}")
    if "network_mode: none" in compose:
        problems.append("compose uses network_mode none")
    sql_files = [path for path in tree_files() if path.suffix == ".sql"]
    if len(sql_files) != 1:
        problems.append(f"expected one sql file, found {len(sql_files)}")
    elif "environment/db/init" not in str(sql_files[0]):
        problems.append("sql file outside environment/db/init")


def check_spdx(problems, pins):
    inventory = json.loads((ROOT / "spdx_inventory.json").read_text(
        encoding="utf-8"))
    names = {item["name"]: item for item in inventory["components"]}
    for name in ("pg8000", "redis"):
        if name not in names:
            problems.append(f"spdx inventory missing {name}")
        elif names[name]["version"] != pins.get(name):
            problems.append(f"spdx version mismatch for {name}")
    for item in inventory["components"]:
        if item["spdx"] not in PERMISSIVE:
            problems.append(f"non permissive license {item}")
    if inventory.get("copyleft_dependencies"):
        problems.append("copyleft dependencies listed")
    provenance = (ROOT / "LICENSE_AND_PROVENANCE.md").read_text(
        encoding="utf-8")
    for needle in ("pg8000", "1.31.2", "BSD-3-Clause", "redis",
                   "5.2.1", "MIT"):
        if needle not in provenance:
            problems.append(f"provenance missing {needle}")
    return inventory


def check_milestones(problems):
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text(
        encoding="utf-8"))
    seen = set()
    for item in dag["milestones"]:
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
        if "PYTHONDONTWRITEBYTECODE=1" not in script:
            problems.append(f"{item['checkpoint']} verify.sh env")
        if "python3 -B" not in script:
            problems.append(f"{item['checkpoint']} verify.sh python3 -B")
        if "| tail" in script or "| head" in script:
            problems.append(f"{item['checkpoint']} verify.sh pipe")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="scan_compliance")
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    problems = []
    files = tree_files()
    pins = check_requirements(problems)
    imports = check_imports(problems)
    reachability = check_reachability(problems)
    duplicates = check_duplicates(problems, files)
    check_text(problems, files)
    check_infra(problems)
    inventory = check_spdx(problems, pins)
    check_milestones(problems)
    report = {
        "pins": pins,
        "application_imports": imports,
        "reachability": reachability,
        "duplicate_files": duplicates,
        "spdx_components": len(inventory["components"]),
        "copyleft_dependencies": [],
        "problems": problems,
    }
    lines = [
        f"modules={reachability['modules']}",
        f"source_bytes={reachability['source_bytes']}",
        f"orphan_modules={len(reachability['orphans'])}",
        f"duplicate_line_rate={reachability['duplicate_line_rate']}",
        f"duplicate_files={len(duplicates)}",
        f"application_imports={','.join(imports)}",
        "copyleft_dependencies=0",
        f"problems={len(problems)}",
    ] + [f"problem: {item}" for item in problems]
    print("\n".join(lines))
    if args.out_dir:
        out = Path(args.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "compliance_scan.txt").write_text(
            "\n".join(lines) + "\n", encoding="utf-8")
        (out / "compliance_scan.json").write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
