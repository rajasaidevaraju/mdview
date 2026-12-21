"""The archive keeps archived documents in archive/. Run with PYTHONPATH=src."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

from mdview.archive import ARCHIVE_FILENAME, ArchiveError, ArchiveStore
from mdview.window import MarkdownViewer


class ArchiveStoreTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        for name in ("a.md", "b.md"):
            (self.folder / name).write_text(name, encoding="utf-8")
        self.store = ArchiveStore(str(self.folder))

    def saved(self):
        return json.loads((self.folder / ARCHIVE_FILENAME).read_text(encoding="utf-8"))

    def test_archive_moves_the_file_and_records_its_path(self):
        self.store.archive("a.md")
        self.assertFalse((self.folder / "a.md").exists())
        self.assertEqual((self.folder / "archive" / "a.md").read_text(), "a.md")
        [entry] = self.saved()["archived"]
        self.assertEqual(entry["file"], "archive/a.md")
        self.assertTrue(entry["archived_at"])
        self.assertTrue(ArchiveStore(str(self.folder)).is_archived("a.md"))

    def test_unarchive_moves_it_back(self):
        self.store.archive("a.md")
        self.store.unarchive("a.md")
        self.assertTrue((self.folder / "a.md").exists())
        self.assertFalse((self.folder / "archive" / "a.md").exists())
        self.assertEqual(self.saved()["archived"], [])

    def test_name_clashes_are_refused_and_change_nothing(self):
        (self.folder / "archive").mkdir()
        (self.folder / "archive" / "a.md").write_text("old", encoding="utf-8")
        with self.assertRaises(ArchiveError):
            self.store.archive("a.md")
        self.assertEqual((self.folder / "a.md").read_text(), "a.md")

        self.store.archive("b.md")
        (self.folder / "b.md").write_text("new", encoding="utf-8")
        with self.assertRaises(ArchiveError):
            self.store.unarchive("b.md")
        self.assertEqual((self.folder / "b.md").read_text(), "new")
        self.assertTrue(self.store.is_archived("b.md"))

    def test_failed_write_puts_the_file_back(self):
        with patch.object(self.store, "_commit", return_value=False):
            with self.assertRaises(ArchiveError):
                self.store.archive("a.md")
        self.assertTrue((self.folder / "a.md").exists())
        self.assertFalse(self.store.is_archived("a.md"))

    def test_prune_migrates_old_entries_and_follows_the_folder(self):
        (self.folder / ARCHIVE_FILENAME).write_text(json.dumps({"version": 1, "archived": [
            {"file": "a.md", "archived_at": "2026-12-01T10:00:00+05:30"},
            {"file": "gone.md", "archived_at": "2026-12-02T10:00:00+05:30"},
        ]}), encoding="utf-8")
        (self.folder / "archive").mkdir()
        (self.folder / "archive" / "by-hand.md").write_text("x", encoding="utf-8")
        store = ArchiveStore(str(self.folder))
        self.assertTrue(store.prune())
        self.assertTrue((self.folder / "archive" / "a.md").exists())
        self.assertFalse((self.folder / "a.md").exists())
        self.assertEqual(self.saved()["archived"], [
            {"file": "archive/a.md", "archived_at": "2026-12-01T10:00:00+05:30"},
            {"file": "archive/by-hand.md", "archived_at": ""},
        ])
        # Settled: a second pass writes nothing
        self.assertFalse(ArchiveStore(str(self.folder)).prune())

    def test_file_layout_matches_python_json(self):
        self.store.archive("a.md")
        text = (self.folder / ARCHIVE_FILENAME).read_text(encoding="utf-8")
        self.assertEqual(text, json.dumps(self.saved(), indent=2) + "\n")


class ArchiveWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        for name in ("a.md", "b.md", "c.md"):
            (self.folder / name).write_text("hello", encoding="utf-8")
        settings = QSettings(str(self.folder / "settings.ini"), QSettings.Format.IniFormat)
        with patch("mdview.window.QSettings", return_value=settings):
            self.window = MarkdownViewer(str(self.folder))
        self.addCleanup(self.window.deleteLater)

    def titles(self):
        return [tab.title for tab in self.window.document_tabs()]

    def tab(self, title):
        return next(t for t in self.window.document_tabs() if t.title == title)

    def test_archive_and_unarchive_round_trip(self):
        self.window.archive_tab(self.tab("b"))
        self.assertEqual(self.titles(), ["a", "c"])
        self.assertTrue((self.folder / "archive" / "b.md").exists())
        self.window.toggle_archive()
        drawer = self.window.archive_drawer
        drawer.unarchive_selected()
        self.assertEqual(sorted(self.titles()), ["a", "b", "c"])
        self.assertTrue((self.folder / "b.md").exists())

    def test_archive_clash_is_reported(self):
        (self.folder / "archive").mkdir()
        (self.folder / "archive" / "b.md").write_text("older", encoding="utf-8")
        self.window.load_docs()
        with patch.object(self.window, "message") as message:
            self.window.archive_tab(self.tab("b"))
        message.assert_called_once()
        self.assertIn("b", self.titles())

    def test_new_names_cannot_take_an_archived_name(self):
        self.window.archive_tab(self.tab("b"))
        with patch("mdview.window.ask_rename", side_effect=["b", None]) as ask:
            self.window.rename_tab(self.tab("a"))
        problem = ask.call_args_list[1].args[4]
        self.assertIn("archived", problem)
        self.assertTrue((self.folder / "a.md").exists())


if __name__ == "__main__":
    unittest.main()
