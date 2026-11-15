#!/usr/bin/env python3
"""Encrypted Hermes snapshots in private GitHub Releases; safe staged restore."""

import argparse
from contextlib import closing
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from urllib.parse import quote

from project_workspace import sync_legacy

DIRECTORIES = ("memories", "skills", "sessions", "cron", "plugins", "hooks", "state",
               "profiles", "locales", "pairing", "platforms", "kanban", "projects")
FILES = ("config.yaml", "SOUL.md", ".env", "auth.json", "channel_directory.json", "gateway_state.json")
EXCLUDED = {".git", "node_modules", "__pycache__", ".venv", "cache", "logs"}
RELEASE_NOTE = "Encrypted Hermes snapshot. Verify checksum before restoring."
SNAPSHOT_ASSETS = {"snapshot.tar.gz.age", "snapshot.tar.gz.age.sha256"}


def retention_plan(releases, current_tag, now):
    """Prune only our completed release shapes, retaining the verified current backup."""
    snapshots = []
    for release in releases:
        tag = release.get("tag_name", "")
        if (release.get("draft") or release.get("prerelease")
                or release.get("body", "").strip() != RELEASE_NOTE
                or {asset.get("name") for asset in release.get("assets", [])} != SNAPSHOT_ASSETS
                or not re.fullmatch(r"backup-\d{8}T\d{6}-\d{6}Z", tag)):
            continue
        try:
            timestamp = dt.datetime.strptime(tag, "backup-%Y%m%dT%H%M%S-%fZ").replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        snapshots.append((timestamp, tag))
    if current_tag not in {tag for _, tag in snapshots}:
        raise ValueError("Verified current backup missing from release inventory; no pruning")
    keep = {current_tag}
    days, months = set(), set()
    for timestamp, tag in sorted(snapshots, reverse=True):
        age = now - timestamp
        if age < dt.timedelta(hours=24):
            keep.add(tag)
        elif age < dt.timedelta(days=30):
            day = timestamp.date()
            if day not in days:
                keep.add(tag)
                days.add(day)
        elif age < dt.timedelta(days=365):
            month = (timestamp.year, timestamp.month)
            if month not in months:
                keep.add(tag)
                months.add(month)
    return sorted(tag for _, tag in snapshots if tag not in keep)


def list_releases(repo):
    # gh --paginate emits one JSON array per page. Decode every page so retention
    # cannot lose recovery points by reasoning over a truncated release inventory.
    result = command("gh", "api", "--paginate", f"repos/{repo}/releases?per_page=100",
                     capture_output=True, text=True)
    remaining = result.stdout.strip()
    releases = []
    decoder = json.JSONDecoder()
    while remaining:
        page, end = decoder.raw_decode(remaining)
        if not isinstance(page, list):
            raise ValueError("Invalid release inventory; no pruning")
        releases.extend(page)
        remaining = remaining[end:].lstrip()
    return releases


def prune_backups(repo, current_tag):
    releases = list_releases(repo)
    tags = retention_plan(releases, current_tag, dt.datetime.now(dt.timezone.utc))
    for tag in tags:
        command("gh", "release", "delete", tag, "--repo", repo, "--yes", "--cleanup-tag")
    return len(tags)


def command(*args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def private_repo(repo):
    result = command("gh", "repo", "view", repo, "--json", "visibility", capture_output=True, text=True)
    if json.loads(result.stdout)["visibility"] != "PRIVATE":
        raise ValueError("Refusing to upload Hermes data to a repository that is not PRIVATE")


def copy_item(source, target, skipped):
    if source.is_symlink():
        skipped.append(str(source.name) + " (symlink)")
        return
    if source.is_dir():
        target.mkdir(parents=True, exist_ok=True)
        for child in sorted(source.iterdir()):
            if child.name in EXCLUDED or child.name.endswith(("-wal", "-shm", ".pyc", ".lock")):
                continue
            copy_item(child, target / child.name, skipped)
    elif source.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.suffix == ".db":
            with closing(sqlite3.connect("file:" + quote(str(source)) + "?mode=ro", uri=True, timeout=30)) as live:
                with closing(sqlite3.connect(target)) as snapshot:
                    live.backup(snapshot)
                    snapshot.execute("PRAGMA journal_mode=DELETE")
                    if snapshot.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                        raise ValueError("SQLite snapshot failed integrity check")
            shutil.copymode(source, target)
        else:
            shutil.copy2(source, target)


def build_archive(home, work):
    stage = work / "stage"
    stage.mkdir()
    skipped = []
    if not (home / "config.yaml").is_file():
        raise ValueError("Hermes config.yaml not found; refusing an empty backup")
    selected = [home / n for n in FILES + DIRECTORIES]
    selected += list(home.glob("*.db"))
    # This directory is also Hermes' downloaded Python/Chromium/tool store.
    # Keep only user scripts at its top level, never reinstallable runtimes.
    for pattern in ("*.py", "*.sh"):
        selected += list((home / "tools").glob(pattern))
    for source in selected:
        if source.exists() or source.is_symlink():
            copy_item(source, stage / "hermes" / source.relative_to(home), skipped)
    source = home / "hermes-agent"
    if (source / ".git").exists():
        metadata = stage / "source"
        metadata.mkdir()
        result = command("git", "-C", source, "rev-parse", "HEAD", capture_output=True, text=True)
        (metadata / "commit.txt").write_text(result.stdout)
        with (metadata / "local-changes.patch").open("wb") as output:
            command("git", "-C", source, "diff", "--binary", "HEAD", stdout=output)
    checksums = {p.relative_to(stage).as_posix(): sha256(p) for p in stage.rglob("*") if p.is_file()}
    manifest = {"created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                "files": checksums, "skipped": skipped,
                "consistency": "SQLite online snapshots per database; ordinary files copied during the run"}
    (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    archive = work / "snapshot.tar.gz"
    with tarfile.open(archive, "w:gz") as output:
        for child in sorted(stage.iterdir()):
            output.add(child, arcname=child.name)
    return archive, len(checksums)


def extract_verified(archive, target):
    if target.exists() and any(target.iterdir()):
        raise ValueError("Restore target must be empty; live Hermes is never overwritten")
    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as source:
        for member in source.getmembers():
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts or not (member.isfile() or member.isdir()):
                raise ValueError("Unsafe archive member")
        source.extractall(target, filter="data")
    manifest = json.loads((target / "manifest.json").read_text())
    for name, digest in manifest["files"].items():
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or sha256(target / name) != digest:
            raise ValueError("Restored file checksum mismatch")
    for path in (target / "hermes").rglob("*.db"):
        with closing(sqlite3.connect(path)) as database:
            if database.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("Restored SQLite database failed integrity check")
    return len(manifest["files"])


def run_backup(config):
    private_repo(config["repo"])
    state = Path(config["state_dir"])
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (state / "backup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for source in config.get("legacy_sources", []):
            print(json.dumps(sync_legacy(Path(source), Path(config["hermes_home"]) / "projects")), flush=True)
        with tempfile.TemporaryDirectory(prefix="hermes-backup-", dir=state) as directory:
            work = Path(directory)
            archive, count = build_archive(Path(config["hermes_home"]), work)
            encrypted = work / "snapshot.tar.gz.age"
            command("age", "-R", config["recipients"], "-o", encrypted, archive)
            tag = dt.datetime.now(dt.timezone.utc).strftime("backup-%Y%m%dT%H%M%S-%fZ")
            digest = sha256(encrypted)
            (work / "snapshot.tar.gz.age.sha256").write_text(digest + "  snapshot.tar.gz.age\n")
            command("gh", "release", "create", tag, "--repo", config["repo"], "--target", "main",
                    "--title", "Hermes backup " + tag[7:], "--notes", RELEASE_NOTE,
                    "--latest=false", encrypted, work / "snapshot.tar.gz.age.sha256", capture_output=True)
            verify = work / "download"
            verify.mkdir()
            command("gh", "release", "download", tag, "--repo", config["repo"], "--pattern", "snapshot.tar.gz.age", "--dir", verify)
            if sha256(verify / encrypted.name) != digest:
                raise ValueError("Remote backup verification failed")
            status = {"last_success_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                      "repo": config["repo"], "tag": tag, "files": count,
                      "encrypted_bytes": encrypted.stat().st_size, "sha256": digest}
            status_path = state / "last-success.json"
            temporary = state / "last-success.tmp"
            temporary.write_text(json.dumps(status, indent=2) + "\n")
            os.replace(temporary, status_path)
            print(json.dumps(status))
            # An upload/download/hash failure above never reaches retention.
            pruned = prune_backups(config["repo"], tag)
            print(f"Retention complete: {pruned} old snapshots removed")


def restore(repo, tag, identity, target):
    private_repo(repo)
    with tempfile.TemporaryDirectory(prefix="hermes-restore-") as directory:
        work = Path(directory)
        command("gh", "release", "download", tag, "--repo", repo, "--pattern", "snapshot.tar.gz.age*", "--dir", work)
        archive = work / "snapshot.tar.gz.age"
        expected = (work / "snapshot.tar.gz.age.sha256").read_text().split()[0]
        if sha256(archive) != expected:
            raise ValueError("Encrypted backup checksum mismatch")
        decrypted = work / "snapshot.tar.gz"
        command("age", "--decrypt", "-i", identity, "-o", decrypted, archive)
        count = extract_verified(decrypted, target)
        print(f"Verified restore: {count} files into {target}; live Hermes unchanged")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run")
    run.add_argument("--config", type=Path, required=True)
    recover = sub.add_parser("restore")
    recover.add_argument("--repo", required=True)
    recover.add_argument("--tag", required=True)
    recover.add_argument("--identity", type=Path, required=True)
    recover.add_argument("--target", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "run":
        run_backup(json.loads(args.config.read_text()))
    else:
        restore(args.repo, args.tag, args.identity, args.target)


if __name__ == "__main__":
    main()
