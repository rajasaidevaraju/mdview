"""What differs between Linux and Windows. Run with PYTHONPATH=src."""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from mdview import textfiles
from mdview.browser import MarkdownBrowser
from mdview.textfiles import (disk_version, read_versioned_text, system_name_problem,
                              write_atomic)
from mdview.watcher import DocsWatcher

# Starts a drawing process, says which, and dies without cleaning up
CRASHING_APP = """
import os
from mdview.mermaid import _acquire_pool
if __name__ == "__main__":
    print(_acquire_pool().submit(os.getpid).result(), flush=True)
    os._exit(1)
"""


def is_alive(pid):
    if os.name == "nt":
        listed = subprocess.run(["tasklist", "/NH", "/FI", f"PID eq {pid}"],
                                capture_output=True, text=True).stdout
        return str(pid) in listed
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class PlatformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def test_a_saved_file_is_at_the_version_reported(self):
        path = str(self.folder / "a.md")
        self.assertEqual(write_atomic(path, "new", expected_version=None), disk_version(path))
        version = write_atomic(path, "again", expected_version=disk_version(path))
        self.assertEqual(version, disk_version(path))
        self.assertEqual(read_versioned_text(path), ("again", version))
        self.assertEqual(os.listdir(self.folder), ["a.md"])

    def test_an_older_file_is_unchanged_since_it_was_read(self):
        path = self.folder / "a.md"
        path.write_text("first")
        time.sleep(0.05)
        path.write_text("other")
        os.utime(path, (1_700_000_000, 1_700_000_000))
        text, version = read_versioned_text(str(path))
        self.assertEqual(version, disk_version(str(path)))
        write_atomic(str(path), text + "!", expected_version=version)
        self.assertEqual(path.read_text(), "other!")

    def test_a_read_only_file_is_left_alone(self):
        path = self.folder / "a.md"
        path.write_text("kept")
        path.chmod(0o444)
        self.addCleanup(path.chmod, 0o644)
        if os.access(path, os.W_OK):
            self.skipTest("running as an administrator")
        with self.assertRaises(PermissionError):
            write_atomic(str(path), "x", expected_version=disk_version(path))
        self.assertEqual(path.read_text(), "kept")
        self.assertEqual(os.listdir(self.folder), ["a.md"])

    def test_names_windows_cannot_have(self):
        with patch.object(textfiles, "WINDOWS", True):
            for name in ("a:b.md", "why?.md", "CON.md", "nul", "com1.md", "folder.", "folder "):
                self.assertIsNotNone(system_name_problem(name), name)
            for name in ("notes.md", "console.md", "v1.2 (draft).md", "com10.md", "é.md"):
                self.assertIsNone(system_name_problem(name), name)
        with patch.object(textfiles, "WINDOWS", False):
            self.assertIsNone(system_name_problem("a:b.md"))

    def test_a_released_folder_can_be_renamed(self):
        inner = self.folder / "guides" / "deep"
        inner.mkdir(parents=True)
        document = inner / "a.md"
        document.write_text("x")
        beside = self.folder / "guides-more"
        beside.mkdir()
        watcher = DocsWatcher()
        watcher.watch([str(self.folder), str(inner.parent), str(inner), str(beside)],
                      [str(document)])
        released = watcher.release(str(inner.parent))
        self.assertEqual(len(released), 3)
        self.assertEqual(len(watcher.watcher.directories()), 2)
        os.rename(inner.parent, self.folder / "renamed")
        os.rename(self.folder / "renamed", inner.parent)
        watcher.resume(released)
        self.assertEqual(len(watcher.watcher.directories()), 4)
        watcher.watch([], [])

    def test_images_on_another_drive_are_not_loaded(self):
        browser = MarkdownBrowser()
        self.addCleanup(browser.deleteLater)
        with patch("mdview.browser.os.path.commonpath", side_effect=ValueError("drives")):
            self.assertIsNone(browser.media_path("a.png"))

    def test_drawing_processes_end_when_the_app_crashes(self):
        script = self.folder / "app.py"
        script.write_text(CRASHING_APP)
        app = subprocess.run([sys.executable, str(script)], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, timeout=60)
        drawer = int(app.stdout)
        end = time.monotonic() + 10
        while is_alive(drawer) and time.monotonic() < end:
            time.sleep(0.1)
        self.assertFalse(is_alive(drawer))


if __name__ == "__main__":
    unittest.main()
