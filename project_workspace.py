#!/usr/bin/env python3
"""Private project journals and non-destructive import of legacy project files."""

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil

EXCLUDED = {".git", ".venv", "venv", "node_modules", "__pycache__", "target", "dist", "build", "vendor", "cache", "logs"}
SUFFIXES = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".sh", ".bash", ".md", ".txt",
            ".json", ".jsonl", ".yaml", ".yml", ".toml", ".lock", ".csv", ".sql", ".rs", ".go", ".css"}
NAMES = {".env", ".env.example", "Dockerfile", "Makefile", "STATUS", "LICENSE"}


def utc_now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def save_json(path, value):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temporary.chmod(0o600)
    os.replace(temporary, path)


def initialize(root, slug, purpose):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", slug):
        raise ValueError("Project name must be a lowercase slug, without slashes")
    project = root / slug
    if project.exists():
        raise ValueError("Project already exists; read its HANDOFF.md instead of reinitializing")
    project.mkdir(parents=True, mode=0o700)
    for directory in ("scripts", "docs", "runs", "outputs", "secrets", "dependencies"):
        (project / directory).mkdir(mode=0o700)
    save_json(project / "project.json", {"name": slug, "purpose": purpose, "created_at_utc": utc_now(),
                                        "status": "initialized", "last_run": None})
    (project / "HANDOFF.md").write_text("# Handoff\n\nStatus: initialized. No run verified yet.\n\n## Next action\n\nDescribe the next concrete step.\n")
    (project / "README.md").write_text(f"# {slug}\n\n{purpose}\n\nRead HANDOFF.md before continuing.\n")
    (project / "docs/LESSONS.md").write_text("# Lessons and evidence\n\nRecord date, observation, evidence, cause, change and validation. Mark hypotheses explicitly.\n")
    (project / "dependencies/README.md").write_text("# Dependencies\n\nRecord runtime versions, lockfiles, install command, required services and configuration variable names. Do not paste secret values here.\n")
    for path in project.rglob("*"):
        if path.is_file():
            path.chmod(0o600)
    return project


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def sync_legacy(source, root):
    """Copy important regular files; never execute, move or delete legacy files."""
    source = source.resolve()
    if not source.is_dir():
        return {"source": str(source), "status": "absent", "copied": 0}
    destination = root / "legacy-imports" / source.name
    if destination.is_relative_to(source):
        raise ValueError("Import destination must be outside the legacy source")
    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    manifest_path = destination / "IMPORT-MANIFEST.json"
    previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    if previous.get("source", str(source)) != str(source):
        raise ValueError("A different source already uses this legacy import name")
    entries = {entry["path"]: {**entry, "source_present": False} for entry in previous.get("files", [])}
    copied = 0
    for current, directories, files in os.walk(source, followlinks=False):
        base = Path(current)
        directories[:] = [name for name in directories if name not in EXCLUDED and not (base / name).is_symlink()]
        for name in sorted(files):
            path = base / name
            if path.is_symlink() or not path.is_file() or (path.suffix.lower() not in SUFFIXES and name not in NAMES):
                continue
            relative = path.relative_to(source)
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            source_digest = digest(path)
            if not target.exists() or digest(target) != source_digest:
                temporary = target.with_name(target.name + ".import-tmp")
                shutil.copy2(path, temporary)
                temporary.chmod(0o600)
                os.replace(temporary, target)
                copied += 1
            entries[relative.as_posix()] = {"path": relative.as_posix(), "sha256": digest(target), "source_present": True,
                            "source_mtime_utc": dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).isoformat(),
                            "event_time_utc": None, "delivery_status": "unknown"}
    manifest = {"source": str(source), "indexed_at_utc": utc_now(), "copied": copied,
                "note": "File modification time is not a verified run/harvest timestamp. Legacy source is still authoritative for running processes. Removed source files are retained in this import.",
                "files": [entries[name] for name in sorted(entries)]}
    save_json(manifest_path, manifest)
    return {"source": str(source), "status": "indexed", "files": len(entries), "copied": copied}


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.home() / ".hermes/projects")
    sub = parser.add_subparsers(dest="action", required=True)
    init = sub.add_parser("init")
    init.add_argument("name")
    init.add_argument("--purpose", required=True)
    sync = sub.add_parser("sync-legacy")
    sync.add_argument("source", type=Path)
    args = parser.parse_args()
    if args.action == "init":
        print(initialize(args.root, args.name, args.purpose))
    else:
        print(json.dumps(sync_legacy(args.source, args.root)))


if __name__ == "__main__":
    main()
