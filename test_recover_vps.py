import datetime as dt
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import recover_vps as recovery
from test_backup import release


class RecoveryTests(unittest.TestCase):
    def test_select_latest_complete_snapshot_not_latest_bad_release(self):
        now = dt.datetime(2026, 11, 14, tzinfo=dt.timezone.utc)
        first = release(now)
        newer = release(now + dt.timedelta(minutes=15))
        broken = {**release(now + dt.timedelta(minutes=30)), "assets": []}
        draft = {**release(now + dt.timedelta(minutes=45)), "draft": True}
        with patch.object(recovery.backup, "command", return_value=SimpleNamespace(stdout=json.dumps([first, broken, draft, newer]))):
            self.assertEqual(recovery.latest_snapshot("test/private"), newer["tag_name"])

    def test_existing_hermes_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "hermes"
            home.mkdir()
            config = home / "config.yaml"
            config.write_text("keep me")
            with (patch.dict(os.environ, {"HERDR_ENV": "1"}),
                  patch.object(recovery.backup, "command") as command):
                with self.assertRaisesRegex(ValueError, "refusing to overwrite"):
                    recovery.recover(root, home=home)
                command.assert_not_called()
            self.assertEqual(config.read_text(), "keep me")

    def test_wrong_recovery_key_is_not_persisted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recipients = root / "recipients.txt"
            recipients.write_text("age1expected\n")
            with (patch.object(recovery.getpass, "getpass", return_value="AGE-SECRET-KEY-TEST"),
                  patch.object(recovery.backup, "command", return_value=SimpleNamespace(stdout="age1wrong\n"))):
                with self.assertRaisesRegex(ValueError, "does not match"):
                    recovery.prepare_identity(root / "identity.txt", recipients)
            self.assertFalse((root / "identity.txt").exists())
            self.assertEqual([p.name for p in root.iterdir()], ["recipients.txt"])

    def test_full_recovery_sequence_with_stubbed_installers(self):
        for service_fails in (False, True):
            with self.subTest(service_fails=service_fails), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                home, config, work = root / "home", root / "config", root / "work"
                commit = "a" * 40
                def restore(repo, tag, identity, stage):
                    (stage / "hermes/memories").mkdir(parents=True)
                    (stage / "hermes/config.yaml").write_text("model: restored\n")
                    (stage / "hermes/.env").write_text("TEST_KEY=test-only\n")
                    (stage / "source").mkdir()
                    (stage / "source/commit.txt").write_text(commit)
                def command(*args, **kwargs):
                    if args[0] == "bash":
                        home.mkdir()
                        (home / "config.yaml").write_text("installer defaults")
                    if service_fails and args == ("systemctl", "start", "hermes-backup.service"):
                        raise RuntimeError("backup service failed")
                    return SimpleNamespace(stdout="")
                with (patch.dict(os.environ, {"HERDR_ENV": "1"}),
                      patch.object(recovery.backup, "private_repo"),
                      patch.object(recovery, "prepare_identity"),
                      patch.object(recovery, "latest_snapshot", return_value="snapshot"),
                      patch.object(recovery.backup, "restore", side_effect=restore),
                      patch.object(recovery.backup, "command", side_effect=command) as calls,
                      patch.object(recovery, "patch_installed_source") as patch_source,
                      patch.object(recovery, "install_services") as services):
                    if service_fails:
                        with self.assertRaisesRegex(RuntimeError, "service failed"):
                            recovery.recover(root, home=home, config_dir=config, work=work)
                    else:
                        recovery.recover(root, home=home, config_dir=config, work=work)
                    patch_source.assert_called_once_with(work / "restored", home / "hermes-agent", commit)
                    services.assert_called_once_with(root, config, home)
                    self.assertIn(("herdr", "integration", "install", "hermes"), [c.args for c in calls.call_args_list])
                self.assertEqual((home / "config.yaml").read_text(), "model: restored\n")
                self.assertEqual((home / ".env").read_text(), "TEST_KEY=test-only\n")
                self.assertEqual((config / "recovery-ready.json").exists(), not service_fails)
                self.assertEqual((work / "restored").exists(), service_fails)


if __name__ == "__main__":
    unittest.main()
