# Private Hermes backup and Codespaces recovery

Encrypted Hermes snapshots are stored as assets in this private repository's
GitHub Releases. The repository itself contains only backup/recovery code.

The VPS runs a systemd timer every 30 minutes, at minute 00 and 30 of each
hour (UTC). `Persistent=true` catches a missed run when the VPS returns.
Successful uploads are downloaded again and checked with SHA-256. Concurrent
backup runs are blocked. Failed commands fail the service; success metadata is
written only after remote verification.

## Included

- Hermes configuration, SOUL, `.env`, and Hermes provider authentication.
- Memories, skills, sessions, cron definitions, plugins, hooks and state.
- Root SQLite databases (including conversation/session, projects and Kanban
  databases), captured with SQLite's online backup API and integrity checked.
- Profiles, locales, pairing/platform data and top-level custom `.py`/`.sh`
  scripts in `tools/`, when present. Downloaded Python/Chromium/tool runtimes
  are excluded and can be reinstalled.
- The installed Hermes source commit and tracked local source changes as a
  patch, preserving the compatibility fixes applied on this VPS.

Logs, caches, dependencies, symlinks and Git repositories are excluded. Ordinary
files are copied during the run; each SQLite database is individually consistent,
not a single atomic snapshot across all databases. Other project directories,
untracked Hermes source files, browser profiles and VPS operating system files
are not included.

## Recovery key — keep an offline copy

The private age identity is stored **only on the VPS** at
`/root/.config/hermes-backup/identity.txt`. Save an independent copy somewhere
you control. Losing both that key and the VPS makes encrypted backups
unrecoverable. The public encryption recipient is in `recipients.txt`.
Never commit the private identity or a decrypted snapshot to this repository.

## Check the automatic job on the VPS

```bash
systemctl status hermes-backup.timer
systemctl list-timers hermes-backup.timer
journalctl -u hermes-backup.service --since today
cat /root/.local/state/hermes-backup/last-success.json
```

Run a backup now:

```bash
systemctl start hermes-backup.service
```

Snapshots are not automatically deleted. Review repository release storage
periodically and keep at least one verified recovery point before removing old
snapshots. There can be 48 full snapshots per day: at an example size of 7 MB
each, that is roughly 336 MB/day or 10 GB per 30 days; actual size grows with
Hermes data. This repository contains private account data even though release
assets are encrypted; keep its visibility PRIVATE.

## Open and restore in GitHub Codespaces

Use **Code → Codespaces → Create codespace on main**. The dev container installs
Python 3.12, GitHub CLI and age. Creating/running a Codespace uses your GitHub
Codespaces allowance; this setup does not start one automatically. Codespaces
stop when idle, so the scheduled production backup runs on the VPS instead.

Authenticate GitHub CLI if the Codespace token cannot read Releases in this
repository. Copy your private age identity into the Codespace temporarily,
outside the repository, and protect it with `chmod 600`.

List snapshots and restore into an **empty staging directory**:

```bash
gh release list --repo vny-cc/hermes-backup
python3 backup.py restore --repo vny-cc/hermes-backup \
  --tag BACKUP_TAG --identity /tmp/hermes-age-identity.txt \
  --target /tmp/hermes-restored
```

The restore verifies the encrypted asset checksum, decrypts it, rejects unsafe
archive members, verifies each file hash, and checks restored SQLite databases.
It never replaces live Hermes files. Inspect the staging directory before
moving its `hermes/` files into your new Hermes home with the gateway stopped.
To preserve the local source fixes, install the source commit in
`source/commit.txt` and apply `source/local-changes.patch` to that checkout.
Delete the temporary identity and decrypted staging files when finished.

Restoring cron definitions also restores scheduled actions. Review them before
starting Hermes on a second machine so scheduled jobs are not duplicated.
