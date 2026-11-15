import json
from pathlib import Path
import tempfile
import unittest

import project_workspace as projects
import backup


class ProjectWorkspaceTests(unittest.TestCase):
    def test_init_and_refuse_overwrite_or_path_escape(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = projects.initialize(root, "example", "Example project")
            self.assertEqual(json.loads((project / "project.json").read_text())["status"], "initialized")
            self.assertTrue((project / "HANDOFF.md").is_file())
            self.assertEqual((project / "project.json").stat().st_mode & 0o777, 0o600)
            for name in ("example", "../outside", "a/b"):
                with self.assertRaises(ValueError):
                    projects.initialize(root, name, "must fail")

    def test_import_changes_without_moving_or_executing_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, workspace = root / "legacy", root / "projects"
            source.mkdir()
            (source / "worker.py").write_text("raise RuntimeError('never execute')\n")
            (source / "results.txt").write_text("test-only-result")
            (source / "node_modules").mkdir()
            (source / "node_modules/a.js").write_text("skip")
            (source / "browser.png").write_bytes(b"skip")
            (source / "external.txt").symlink_to("/etc/passwd")
            first = projects.sync_legacy(source, workspace)
            self.assertEqual(first["copied"], 2)
            imported = workspace / "legacy-imports/legacy"
            self.assertTrue((source / "worker.py").exists())
            self.assertFalse((imported / "node_modules").exists())
            self.assertFalse((imported / "external.txt").exists())
            self.assertFalse((imported / "browser.png").exists())
            self.assertEqual(projects.sync_legacy(source, workspace)["copied"], 0)
            (source / "results.txt").write_text("updated")
            self.assertEqual(projects.sync_legacy(source, workspace)["copied"], 1)
            self.assertEqual((imported / "results.txt").read_text(), "updated")
            (source / "results.txt").unlink()
            projects.sync_legacy(source, workspace)
            self.assertTrue((imported / "results.txt").exists())
            manifest = json.loads((imported / "IMPORT-MANIFEST.json").read_text())
            result = next(entry for entry in manifest["files"] if entry["path"] == "results.txt")
            self.assertIsNone(result["event_time_utc"])
            self.assertEqual(result["delivery_status"], "unknown")
            self.assertFalse(result["source_present"])

    def test_import_refuses_destination_inside_source(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            with self.assertRaises(ValueError):
                projects.sync_legacy(source, source / "projects")

    def test_central_projects_survive_backup_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            home.mkdir()
            (home / "config.yaml").write_text("model: test\n")
            projects.initialize(home / "projects", "example", "Test")
            work = root / "work"
            work.mkdir()
            archive, _ = backup.build_archive(home, work)
            backup.extract_verified(archive, root / "restored")
            self.assertTrue((root / "restored/hermes/projects/example/HANDOFF.md").is_file())


if __name__ == "__main__":
    unittest.main()
