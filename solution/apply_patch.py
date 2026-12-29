#!/usr/bin/env python3
"""Apply a unified diff using only the Python standard library.

The verifier image is a slim Python image, so patch application must
not depend on external version control or patch binaries. This small
applier handles the ordinary unified diff shape used by the reference
and alternative implementation patches in this repository: file
creation, deletion, rename, and context hunks with exact verification
of every context and removed line before anything is written.
"""

import re
import sys
from pathlib import Path

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _clean_path(raw):
    raw = raw.strip().split("\t")[0].strip()
    if raw == "/dev/null":
        return None
    if raw.startswith(("a/", "b/")):
        raw = raw[2:]
    path = Path(raw)
    if path.is_absolute() or ".." in path.parts or not raw:
        raise ValueError(f"unsafe patch path: {raw!r}")
    return path


def _same_line(left, right):
    return left.rstrip("\r\n") == right.rstrip("\r\n")


def _parse_patch(text):
    lines = text.splitlines(keepends=True)
    files = []
    current = None
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("diff --git "):
            current = {"old_path": None, "new_path": None, "hunks": []}
            files.append(current)
            index += 1
            continue
        if current is None:
            index += 1
            continue
        if line.startswith("--- "):
            current["old_path"] = _clean_path(line[4:])
            index += 1
            continue
        if line.startswith("+++ "):
            current["new_path"] = _clean_path(line[4:])
            index += 1
            continue
        match = HUNK_RE.match(line)
        if match:
            old_start = int(match.group(1))
            old_count = int(match.group(2) or "1")
            new_start = int(match.group(3))
            new_count = int(match.group(4) or "1")
            body = []
            old_seen = 0
            new_seen = 0
            index += 1
            while index < len(lines) and (
                    old_seen < old_count or new_seen < new_count):
                body_line = lines[index]
                if body_line.startswith("\\"):
                    body.append(body_line)
                elif body_line.startswith("+"):
                    body.append(body_line)
                    new_seen += 1
                elif body_line.startswith("-"):
                    body.append(body_line)
                    old_seen += 1
                elif body_line.startswith(" ") or body_line in ("\n", ""):
                    body.append(body_line)
                    old_seen += 1
                    new_seen += 1
                else:
                    raise ValueError(f"bad hunk line: {body_line!r}")
                index += 1
            if old_seen != old_count or new_seen != new_count:
                raise ValueError(
                    f"hunk count mismatch old {old_seen}/{old_count} "
                    f"new {new_seen}/{new_count}")
            current["hunks"].append({
                "old_start": old_start,
                "old_count": old_count,
                "new_start": new_start,
                "new_count": new_count,
                "body": body,
            })
            continue
        index += 1
    if not files:
        raise ValueError("no file diffs found in patch")
    for entry in files:
        if entry["old_path"] is None and entry["new_path"] is None:
            raise ValueError("patch entry has no paths")
        if not entry["hunks"]:
            raise ValueError(f"patch entry has no hunks: {entry}")
    return files


def _apply_entry(root, entry):
    old_path = entry["old_path"]
    new_path = entry["new_path"]
    source = []
    if old_path is not None:
        source_file = root / old_path
        if not source_file.is_file():
            raise ValueError(f"patch source missing: {old_path}")
        source = source_file.read_text(
            encoding="utf-8").splitlines(keepends=True)
    output = []
    position = 0
    for hunk in entry["hunks"]:
        if hunk["old_count"] == 0:
            start = hunk["old_start"]
        else:
            start = hunk["old_start"] - 1
        if start < position or start > len(source):
            raise ValueError(
                f"hunk start {start} out of order for {old_path}")
        output.extend(source[position:start])
        position = start
        for body_line in hunk["body"]:
            if body_line.startswith("\\"):
                if output:
                    output[-1] = output[-1].rstrip("\r\n")
                continue
            if body_line.startswith("+"):
                output.append(body_line[1:])
                continue
            expected = body_line[1:] if body_line.startswith(
                (" ", "-")) else "\n"
            if position >= len(source) or not _same_line(
                    source[position], expected):
                raise ValueError(
                    f"patch context mismatch in {old_path} "
                    f"at source line {position + 1}")
            if body_line.startswith(" ") or body_line in ("\n", ""):
                output.append(source[position])
            position += 1
    output.extend(source[position:])
    return old_path, new_path, "".join(output)


def apply_patch(root, patch_path):
    root = Path(root).resolve()
    patch_path = Path(patch_path)
    if not patch_path.is_file():
        patch_path = root / patch_path
    entries = _parse_patch(patch_path.read_text(encoding="utf-8"))
    planned = [_apply_entry(root, entry) for entry in entries]
    for old_path, new_path, content in planned:
        if new_path is None:
            if content:
                raise ValueError(f"deletion left content in {old_path}")
            (root / old_path).unlink()
            continue
        target = root / new_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        if old_path is not None and old_path != new_path:
            (root / old_path).unlink()
    return len(planned)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 2:
        print("usage: apply_patch.py ROOT PATCH", file=sys.stderr)
        return 2
    root, patch = argv
    count = apply_patch(root, patch)
    print(f"applied {Path(patch).name} files={count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
