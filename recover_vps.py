#!/usr/bin/env python3
"""Fresh-root Ubuntu/Debian VPS recovery, launched inside a Herdr pane."""

import argparse
import fcntl
import getpass
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

import backup

INSTALLER = "https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh"


def latest_snapshot(repo):
    candidates = [release["tag_name"] for release in backup.list_releases(repo)
                  if not release.get("draft") and not release.get("prerelease")
                  and release.get("body", "").strip() == backup.RELEASE_NOTE
                  and {asset["name"] for asset in release.get("assets", [])} == backup.SNAPSHOT_ASSETS
                  and re.fullmatch(r"backup-\d{8}T\d{6}-\d{6}Z", release.get("tag_name", ""))]
    if not candidates:
        raise ValueError("No recognized complete snapshot in the release inventory")
    return max(candidates)


def prepare_identity(identity, recipients):
    temporary = None
    candidate = identity
    if not identity.exists():
        secret = getpass.getpass("Tempel baris AGE-SECRET-KEY dari identity.txt (tersembunyi): ").strip()
        if not secret.startswith("AGE-SECRET-KEY-") or "\n" in secret:
            raise ValueError("Paste only the AGE-SECRET-KEY line, without comments")
        fd, temporary = tempfile.mkstemp(prefix=".identity-", dir=identity.parent)
        candidate = Path(temporary)
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            output.write(secret + "\n")
    try:
        result = backup.command("age-keygen", "-y", candidate, capture_output=True, text=True)
        if result.stdout.strip() not in recipients.read_text().splitlines():
            raise ValueError("Recovery key does not match this backup repository's encryption recipient")
        if temporary:
            os.replace(temporary, identity)
        identity.chmod(0o600)
    finally:
        if temporary and Path(temporary).exists():
            Path(temporary).unlink()


def source_commit(stage):
    commit = (stage / "source/commit.txt").read_text().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Invalid Hermes source commit in snapshot")
    return commit


def deploy_home(restored, home):
    """Called only after the fresh-VPS guard, installer and staged validation."""
    for source in restored.iterdir():
        target = home / source.name
        if source.is_symlink():
            raise ValueError("Unexpected symlink in restored Hermes data")
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True)
        else:
            shutil.copy2(source, target)


def patch_installed_source(stage, source, commit):
    actual = backup.command("git", "-C", source, "rev-parse", "HEAD", capture_output=True, text=True).stdout.strip()
    if actual != commit:
        raise ValueError("Installer did not install the recorded source commit")
    patch = stage / "source/local-changes.patch"
    if patch.stat().st_size:
        backup.command("git", "-C", source, "apply", "--check", patch)
        backup.command("git", "-C", source, "apply", patch)


def install_services(repo_dir, config_dir, home):
    config = {"repo": "vny-cc/hermes-backup", "hermes_home": str(home),
              "recipients": str(repo_dir / "recipients.txt"),
              "state_dir": "/root/.local/state/hermes-backup"}
    path = config_dir / "config.json"
    path.write_text(json.dumps(config, indent=2) + "\n")
    path.chmod(0o600)
    for name in ("hermes-backup.service", "hermes-backup.timer"):
        shutil.copy2(repo_dir / "systemd" / name, Path("/etc/systemd/system") / name)
    backup.command("systemctl", "daemon-reload")
    backup.command("hermes", "gateway", "install", "--system", "--run-as-user", "root",
                   "--start-now", "--start-on-login")
    backup.command("systemctl", "enable", "--now", "hermes-backup.timer")


def recover(repo_dir, *, home=Path("/root/.hermes"),
            config_dir=Path("/root/.config/hermes-backup"),
            work=Path("/root/.local/state/hermes-recovery")):
    if os.geteuid() != 0 or Path.home() != Path("/root"):
        raise ValueError("This recovery entry point supports root on a fresh Ubuntu/Debian VPS")
    if os.environ.get("HERDR_ENV") != "1":
        raise ValueError("Run bootstrap-vps.sh to open the recovery inside Herdr")
    if home.is_symlink() or (home / "config.yaml").exists() or (home / "config.yaml").is_symlink():
        raise ValueError("Hermes config already exists: refusing to overwrite an existing VPS")
    config_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = config_dir / "recovery-ready.json"
    if marker.exists():
        raise ValueError("Recovery is already complete")
    backup.private_repo("vny-cc/hermes-backup")
    identity = config_dir / "identity.txt"
    prepare_identity(identity, repo_dir / "recipients.txt")
    tag = latest_snapshot("vny-cc/hermes-backup")
    work.mkdir(parents=True, exist_ok=True, mode=0o700)
    stage = work / "restored"
    print("→ Download, decrypt, hash-check and SQLite-check:", tag, flush=True)
    backup.restore("vny-cc/hermes-backup", tag, identity, stage)
    commit = source_commit(stage)
    installer = work / "install-hermes.sh"
    backup.command("curl", "-fsSL", "--retry", "3", INSTALLER, "-o", installer)
    print("→ Install Hermes at the recorded commit:", commit, flush=True)
    backup.command("bash", installer, "--commit", commit, "--non-interactive")
    # The installer may create defaults; only this freshly installed home may be replaced.
    patch_installed_source(stage, home / "hermes-agent", commit)
    deploy_home(stage / "hermes", home)
    backup.command("herdr", "integration", "install", "hermes")
    install_services(repo_dir, config_dir, home)
    backup.command("systemctl", "start", "hermes-backup.service")
    backup.command("systemctl", "is-active", "--quiet", "hermes-gateway.service")
    backup.command("systemctl", "is-enabled", "hermes-backup.timer")
    marker.write_text(json.dumps({"snapshot": tag, "source_commit": commit}, indent=2) + "\n")
    # The verified live home and encrypted release remain; remove decrypted staging copies.
    shutil.rmtree(stage)
    print("✓ Hermes restored; gateway and 15-minute backups ready. Opening Hermes.", flush=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", action="store_true", help="Print the recovery plan without changing this VPS")
    args = parser.parse_args()
    if args.plan:
        print("Fresh root VPS only → verify private repo/key → restore latest snapshot to staging → "
              "install recorded Hermes commit → apply recorded source patch → restore home → "
              "install Herdr integration → start system gateway + 15-minute backups → open Hermes")
        return
    config_dir = Path.home() / ".config/hermes-backup"
    config_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (config_dir / "recovery.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        recover(Path(__file__).resolve().parent)


if __name__ == "__main__":
    main()
