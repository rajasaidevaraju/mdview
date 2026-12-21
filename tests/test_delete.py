"""Deleting documents from a tab and from the archive drawer. Run with PYTHONPATH=src."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

from mdview.window import MarkdownViewer


def fake_trash(path):
    """Stands in for the real trash, which would collect test files."""
    try:
        os.remove(path)
    except OSError:
        return False, ""
    return True, ""


class DeleteTests(unittest.TestCase):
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
        trash = patch("mdview.window.QFile.moveToTrash", side_effect=fake_trash)
        trash.start()
        self.addCleanup(trash.stop)

    def titles(self):
        return [tab.title for tab in self.window.document_tabs()]

    def tab(self, title):
        return next(t for t in self.window.document_tabs() if t.title == title)

    def test_cancel_keeps_the_file(self):
        with patch("mdview.window.ask_delete", return_value=False):
            self.window.delete_tab(self.tab("b"))
        self.assertTrue((self.folder / "b.md").exists())
        self.assertEqual(self.titles(), ["a", "b", "c"])

    def test_delete_tab_removes_file_and_tab(self):
        with patch("mdview.window.ask_delete", return_value=True):
            self.window.delete_tab(self.tab("b"))
        self.assertFalse((self.folder / "b.md").exists())
        self.assertEqual(self.titles(), ["a", "c"])

    def test_delete_dirty_tab_does_not_ask_to_save(self):
        tab = self.tab("b")
        self.window.tabs.setCurrentWidget(tab)
        self.window.toggle_edit_mode()
        tab.editor.setPlainText("changed")
        self.assertTrue(tab.is_dirty())
        with patch("mdview.window.ask_delete", return_value=True) as ask, \
                patch.object(self.window, "ask_to_save") as save:
            self.window.delete_tab(tab)
        self.assertTrue(ask.call_args.kwargs["dirty"])
        save.assert_not_called()
        self.assertFalse((self.folder / "b.md").exists())
        self.assertEqual(self.titles(), ["a", "c"])

    def test_delete_from_archive_drawer(self):
        self.window.archive_tab(self.tab("b"))
        self.window.toggle_archive()
        drawer = self.window.archive_drawer
        self.assertEqual(drawer.selected_name(), "b.md")
        with patch("mdview.window.ask_delete", return_value=True):
            drawer.delete_selected()
        self.assertFalse((self.folder / "b.md").exists())
        self.assertFalse(self.window.archive_store.is_archived("b.md"))
        self.assertEqual(drawer.list.count(), 0)
        self.assertEqual(self.titles(), ["a", "c"])

    def test_failed_trash_reports_and_keeps_everything(self):
        with patch("mdview.window.ask_delete", return_value=True), \
                patch("mdview.window.QFile.moveToTrash", return_value=(False, "")), \
                patch.object(self.window, "message") as message:
            self.window.delete_tab(self.tab("b"))
        message.assert_called_once()
        self.assertTrue((self.folder / "b.md").exists())
        self.assertEqual(self.titles(), ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
