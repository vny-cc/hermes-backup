import io
import datetime as dt
import json
from pathlib import Path
import sqlite3
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import backup


class BackupTests(unittest.TestCase):
    def test_snapshot_preserves_wal_data_and_restores_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            home.mkdir()
            (home / "config.yaml").write_text("model: test\n")
            (home / ".env").write_text("API_KEY=example-test-only\n")
            (home / "memories").mkdir()
            (home / "memories" / "outside").symlink_to("/etc/passwd")
            (home / "tools" / "python-runtime").mkdir(parents=True)
            (home / "tools/python-runtime/binary").write_bytes(b"reinstallable")
            (home / "tools/custom.py").write_text("print('custom')\n")
            with sqlite3.connect(home / "state.db") as database:
                database.execute("PRAGMA journal_mode=WAL")
                database.execute("CREATE TABLE example (value TEXT)")
                database.execute("INSERT INTO example VALUES ('committed WAL row')")
                database.commit()
                work = root / "work"
                work.mkdir()
                archive, count = backup.build_archive(home, work)
                target = root / "restored"
                self.assertEqual(backup.extract_verified(archive, target), count)
                with sqlite3.connect(target / "hermes/state.db") as restored:
                    self.assertEqual(restored.execute("SELECT value FROM example").fetchone()[0],
                                     "committed WAL row")
                self.assertEqual((target / "hermes/.env").read_text(), "API_KEY=example-test-only\n")
                self.assertFalse((target / "hermes/memories/outside").exists())
                self.assertTrue((target / "hermes/tools/custom.py").exists())
                self.assertFalse((target / "hermes/tools/python-runtime").exists())
                self.assertFalse((target / "hermes/state.db-wal").exists())

    def test_missing_config_fails_instead_of_uploading_empty_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "config.yaml"):
                backup.build_archive(root / "missing", root)

    def test_restore_rejects_live_nonempty_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            (target / "existing.txt").write_text("keep")
            with self.assertRaisesRegex(ValueError, "empty"):
                backup.extract_verified(target / "unused", target)
            self.assertEqual((target / "existing.txt").read_text(), "keep")

    def test_restore_rejects_traversal_and_links(self):
        for name, kind in (("../escape", tarfile.REGTYPE), ("link", tarfile.SYMTYPE)):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                archive = root / "bad.tar.gz"
                with tarfile.open(archive, "w:gz") as output:
                    member = tarfile.TarInfo(name)
                    member.type = kind
                    member.linkname = "/etc/passwd" if kind == tarfile.SYMTYPE else ""
                    output.addfile(member)
                with self.assertRaisesRegex(ValueError, "Unsafe"):
                    backup.extract_verified(archive, root / "target")

    def test_restore_rejects_changed_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "bad.tar.gz"
            manifest = json.dumps({"files": {"hermes/config.yaml": "0" * 64}}).encode()
            with tarfile.open(archive, "w:gz") as output:
                for name, data in (("manifest.json", manifest), ("hermes/config.yaml", b"changed")):
                    member = tarfile.TarInfo(name)
                    member.size = len(data)
                    output.addfile(member, io.BytesIO(data))
            with self.assertRaisesRegex(ValueError, "checksum"):
                backup.extract_verified(archive, root / "target")

    def test_upload_requires_private_repository(self):
        with patch.object(backup, "command", return_value=SimpleNamespace(stdout='{"visibility":"PUBLIC"}')):
            with self.assertRaisesRegex(ValueError, "PRIVATE"):
                backup.private_repo("test/public")


def release(timestamp):
    return {"tag_name": timestamp.strftime("backup-%Y%m%dT%H%M%S-%fZ"),
            "body": backup.RELEASE_NOTE, "draft": False, "prerelease": False,
            "assets": [{"name": name} for name in backup.SNAPSHOT_ASSETS]}


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime(2026, 11, 14, 12, tzinfo=dt.timezone.utc)
        self.current = release(self.now)

    def test_keeps_recent_daily_monthly_and_current(self):
        offsets = [0, 1, 23, 24, 25, 48, 49, 31 * 24, 32 * 24, 70 * 24, 366 * 24]
        releases = [release(self.now - dt.timedelta(hours=hours)) for hours in offsets]
        deleted = backup.retention_plan(releases, self.current["tag_name"], self.now)
        self.assertEqual(set(deleted), {releases[i]["tag_name"] for i in (4, 6, 8, 10)})
        self.assertNotIn(self.current["tag_name"], deleted)

    def test_current_verified_snapshot_is_protected_even_when_old(self):
        old = release(self.now - dt.timedelta(days=400))
        self.assertEqual(backup.retention_plan([old], old["tag_name"], self.now), [])

    def test_unrecognized_draft_and_future_releases_survive(self):
        old = self.now - dt.timedelta(days=400)
        releases = [self.current, release(self.now + dt.timedelta(days=1))]
        for change in ({"draft": True}, {"prerelease": True}, {"body": "manual archive"},
                       {"assets": []}, {"tag_name": "v1.0"}):
            releases.append({**release(old), **change})
        self.assertEqual(backup.retention_plan(releases, self.current["tag_name"], self.now), [])

    def test_missing_current_backup_blocks_all_deletions(self):
        with self.assertRaisesRegex(ValueError, "no pruning"):
            backup.retention_plan([], self.current["tag_name"], self.now)

    def test_inventory_includes_every_page(self):
        old = release(self.now - dt.timedelta(days=400))
        pages = json.dumps([self.current]) + "\n" + json.dumps([old])
        with patch.object(backup, "command", return_value=SimpleNamespace(stdout=pages)) as command:
            self.assertEqual(backup.prune_backups("test/private", self.current["tag_name"]), 1)
        self.assertEqual(command.call_count, 2)
        self.assertEqual(command.call_args.args[3], old["tag_name"])

    def test_retention_only_runs_after_remote_verification(self):
        for mode in ("upload-failed", "bad-checksum", "success"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                archive = root / "snapshot.tar.gz"
                archive.write_bytes(b"test archive")
                config = {"repo": "test/private", "state_dir": str(root / "state"),
                          "hermes_home": str(root), "recipients": "public-key-file"}
                def fake_command(*args, **kwargs):
                    if args[0] == "age":
                        Path(args[4]).write_bytes(b"encrypted")
                    elif args[:3] == ("gh", "release", "create") and mode == "upload-failed":
                        raise RuntimeError("upload failed")
                    elif args[:3] == ("gh", "release", "download"):
                        output = Path(args[args.index("--dir") + 1]) / "snapshot.tar.gz.age"
                        output.write_bytes(b"wrong" if mode == "bad-checksum" else b"encrypted")
                    return SimpleNamespace(stdout="")
                with (patch.object(backup, "private_repo"),
                      patch.object(backup, "build_archive", return_value=(archive, 1)),
                      patch.object(backup, "command", side_effect=fake_command),
                      patch.object(backup, "prune_backups", return_value=0) as prune):
                    if mode == "success":
                        backup.run_backup(config)
                        prune.assert_called_once()
                        self.assertTrue((root / "state/last-success.json").is_file())
                    else:
                        with self.assertRaises((RuntimeError, ValueError)):
                            backup.run_backup(config)
                        prune.assert_not_called()
                        self.assertFalse((root / "state/last-success.json").exists())


if __name__ == "__main__":
    unittest.main()
