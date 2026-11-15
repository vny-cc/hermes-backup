# Private Hermes backup and Codespaces recovery

**Panduan bahasa Indonesia:** [Pemulihan VPS baru, satu perintah, Herdr, dan pengecekan backup](PANDUAN-PEMULIHAN.md).

**Pusat proyek lintas sesi:** [Aturan script, hasil, dependensi, resource dan evaluasi](PANDUAN-PROYEK.md).

Encrypted Hermes snapshots are stored as assets in this private repository's
GitHub Releases. The repository itself contains only backup/recovery code.

The VPS runs a systemd timer every 15 minutes, at minute 00, 15, 30 and 45 of each
hour (UTC). `Persistent=true` catches a missed run when the VPS returns.
Successful uploads are downloaded again and checked with SHA-256. Concurrent
backup runs are blocked. Failed commands fail the service; success metadata is
written only after remote verification.

## Included

- Hermes configuration, SOUL, `.env`, and Hermes provider authentication.
- Memories, skills, sessions, cron definitions, plugins, hooks and state.
- Central `projects/` journals, scripts, dependencies, outputs and private resource files.
- Selected important files from `/root/farming`, mirrored non-destructively into
  `projects/legacy-imports/farming/` before each backup on the current VPS.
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
are not included beyond the selected legacy-file import documented in
`PANDUAN-PROYEK.md`.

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

After a newly uploaded snapshot has been downloaded and its checksum verified,
automatic retention keeps all snapshots under 24 hours old, the newest snapshot
per UTC day from 24 hours to 30 days old, and the newest per UTC month from 30
to 365 days old. Older snapshots are deleted. The current verified snapshot is
always retained. Unrecognized releases, drafts and releases with unexpected
assets or notes are never pruned. A failed upload or verification does not run
retention. All release-list pages are inspected before deletions begin.

There can be 96 full snapshots per day: at an example size of 7 MB each, that
is roughly 672 MB/day uploaded, plus download traffic for verification. Retention
limits stored snapshot counts; actual sizes grow with Hermes data. This
repository contains private account data even though release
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

## One-command recovery on a replacement VPS

On a fresh Ubuntu/Debian root VPS, run:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/vny-cc/exsala-hermes-mod/50d5cb785a0a42c1d62bc456bb6f8710066ced4f/bootstrap-vps.sh)
```

This URL is pinned to the bootstrap commit and works without merging its PR.
You still need GitHub account access and the offline recovery key. The command
downloads public bootstrap code only; encrypted data stays in this private repo.

The public `bootstrap-vps.sh` in `vny-cc/exsala-hermes-mod` installs Herdr and the
minimal dependencies, obtains GitHub device login and clones this private repo.
It then invokes `recover_vps.py` inside a Herdr pane. Provide the private age
key via the hidden prompt; no key is embedded in the public script.

The recovery script downloads the newest complete snapshot and validates it,
installs the exact Hermes source commit recorded in the snapshot using the
official installer, applies its tracked local patch, and restores the data.
It installs Herdr's Hermes integration, starts the system gateway, enables
15-minute backups and checks one backup run. The pane opens Hermes only after
those checks pass. Reattach later with `hermes-herdr`.

This entry point is for a fresh Ubuntu/Debian **root VPS with systemd**, not a
Codespace. An existing Hermes configuration is never automatically overwritten.
Do not run both the old and replacement gateway with the same restored cron
jobs active. Selected legacy project files are restored inside the central
`projects/legacy-imports/` archive, not to their old external paths. Other external
project folders and old Herdr layouts are not included. Full installation has been tested using stubbed
installers; a separate clean-VPS end-to-end install has not yet been performed.
