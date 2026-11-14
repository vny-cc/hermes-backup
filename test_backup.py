import io
import json
from pathlib import Path
import sqlite3
import tarfile
import tempfile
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
        from types import SimpleNamespace
        with patch.object(backup, "command", return_value=SimpleNamespace(stdout='{"visibility":"PUBLIC"}')):
            with self.assertRaisesRegex(ValueError, "PRIVATE"):
                backup.private_repo("test/public")


if __name__ == "__main__":
    unittest.main()
