import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from tools.build_extension import build, ROOT

spec = importlib.util.spec_from_file_location("jobs", ROOT / "extension/jobs.py")
jobs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(jobs)


class ExtensionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "project files"
        self.scene = self.root / "scene.blend"

    def test_archive_and_demo(self):
        path = build(self.root)
        original = path.read_bytes()
        self.assertEqual(build(self.root).read_bytes(), original)
        with ZipFile(path) as archive:
            self.assertIn("blender_manifest.toml", archive.namelist())
            self.assertIn("__init__.py", archive.namelist())
            for _, cmd in jobs.steps("blender", self.root, None, "DEMO", True):
                script = Path(cmd[cmd.index("-P") + 1]).relative_to(jobs.ROOT)
                self.assertIn(script.as_posix(), archive.namelist())
                self.assertIn("--disable-autoexec", cmd)
            self.assertFalse(any("storage" in n or "config" in n for n in archive.namelist()))

    def test_unique_output_and_optional_frames(self):
        a, b = [jobs.Job("blender", self.root, self.scene, "CAM", flag)
                for flag in (False, True)]
        self.assertNotEqual(a.folder, b.folder)
        self.assertEqual((a.total, b.total), (3, 4))
        self.assertIn(str(self.scene), a.queue[0][1])

    @patch.object(subprocess, "Popen")
    def test_fail_closed(self, spawn):
        job = jobs.Job("blender", self.root, self.scene, "CAM", True)
        spawn.return_value.poll.return_value = 1
        self.assertTrue(job.advance())
        self.assertFalse(job.advance())
        self.assertIn("Failed", job.status)
        spawn.assert_called_once()

    @patch.object(subprocess, "Popen")
    def test_cancel(self, spawn):
        job = jobs.Job("blender", self.root, None, "DEMO", False)
        job.advance()
        spawn.return_value.poll.side_effect = [None, -1]
        job.stop()
        self.assertFalse(job.advance())
        self.assertEqual(job.status, "Cancelled")
        spawn.return_value.terminate.assert_called_once()

    @patch.object(subprocess, "Popen")
    def test_intersection_report(self, spawn):
        job = jobs.Job("blender", self.root, self.scene, "CHECK", False)
        job.advance()
        (job.folder / "clip_report.json").write_text("{}")
        spawn.return_value.poll.return_value = 2
        self.assertFalse(job.advance())
        self.assertEqual(job.status, "Intersections found")
