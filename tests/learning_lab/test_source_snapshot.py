"""Exercise the local snapshot tool in a disposable Git repository."""

import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "devtools/learning_lab/source_snapshot.py"
spec = importlib.util.spec_from_file_location("source_snapshot", SCRIPT)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class SourceSnapshotTest(unittest.TestCase):
    def git(self, *args):
        output = subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=t@example.org", *args],
            cwd=self.root,
        )
        return output.decode().strip()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "--quiet")
        (self.root / "docs").mkdir()
        self.paths = ["docs/sample file.md", "data.txt"]
        for name in self.paths:
            (self.root / name).write_text("one", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "start")

    def test_snapshot_stays_pinned(self):
        record = tool.snapshot(self.root, self.paths)
        self.assertEqual(record["commit"], self.git("rev-parse", "HEAD"))
        expected = self.git("rev-parse", "HEAD:data.txt")
        self.assertEqual(record["files"]["data.txt"], expected)
        (self.root / "data.txt").write_text("two", encoding="utf-8")
        self.assertEqual(tool.snapshot(self.root, self.paths[::-1]), record)
        self.git("commit", "-qam", "advance")
        tool.verify(self.root, record)
        self.assertNotEqual(tool.snapshot(self.root, self.paths), record)

    def test_mismatch_and_invalid_input(self):
        record = tool.snapshot(self.root, self.paths)
        record["files"]["data.txt"] = "0" * 40
        with self.assertRaises(ValueError):
            tool.verify(self.root, record)
        for data in [None, {}, {"files": {}, "commit": "HEAD"}, {"files": []}]:
            with self.assertRaises(ValueError):
                tool.verify(self.root, data)

    def test_only_exact_regular_files(self):
        for names in [[], ["docs"], ["missing"], ["*.txt"], ["data.txt"] * 2]:
            with self.subTest(names=names), self.assertRaises(ValueError):
                tool.snapshot(self.root, names)

    def test_symbolic_link_is_rejected(self):
        blob = self.git("rev-parse", "HEAD:data.txt")
        self.git("update-index", "--add", "--cacheinfo", f"120000,{blob},link")
        self.git("commit", "-qm", "add link")
        with self.assertRaises(ValueError):
            tool.snapshot(self.root, ["link"])
