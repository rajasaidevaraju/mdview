"""Default text size and saved zooms. Run with PYTHONPATH=src."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

from mdview.browser import migrate_zooms, stored_zoom, zoom_key
from mdview.fonts import DOCUMENT_POINT_SIZE, EDITOR_POINT_SIZE
from mdview.window import MarkdownViewer


class ZoomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / "docs"
        (self.folder / "sub").mkdir(parents=True)
        for name in ("a.md", "b.md", "sub/c.md"):
            (self.folder / name).write_text(f"# {name}\n", encoding="utf-8")
        self.settings = QSettings(str(Path(directory.name) / "s.ini"),
                                  QSettings.Format.IniFormat)

    def open(self):
        with patch("mdview.window.QSettings", return_value=self.settings):
            window = MarkdownViewer(str(self.folder))
        self.addCleanup(window.deleteLater)
        return window

    def path(self, name):
        return str(self.folder / name)

    def tab(self, window, name):
        return next(t for t in window.document_tabs() if t.file_path == self.path(name))

    def test_documents_start_at_the_reading_size(self):
        tab = self.open().current_tab()
        self.assertEqual(tab.ensure_browser().font().pointSizeF(), DOCUMENT_POINT_SIZE)
        self.assertEqual(tab.ensure_editor().font().pointSizeF(), EDITOR_POINT_SIZE)

    def test_older_zooms_keep_their_size_and_move_once(self):
        for name, offset in (("a.md", 3), ("b.md", 4), ("sub/c.md", 7)):
            self.settings.setValue(zoom_key(self.path(name)), offset)
        for _ in range(2):
            migrate_zooms(self.settings)
            sizes = [DOCUMENT_POINT_SIZE + stored_zoom(self.settings, self.path(name))
                     for name in ("a.md", "b.md", "sub/c.md")]
            self.assertEqual(sizes, [13, 14, 17])
        self.assertFalse(self.settings.contains(zoom_key(self.path("b.md"))))

    def test_zoom_follows_into_the_archive_and_back(self):
        window = self.open()
        window.show()
        tab = self.tab(window, "sub/c.md")
        window.tabs.setCurrentWidget(tab)
        window.zoom_in()
        window.zoom_in()
        window.archive_tab(tab)
        self.assertEqual(stored_zoom(self.settings, self.path("archive/c.md")), 2)
        self.assertFalse(self.settings.contains(zoom_key(self.path("sub/c.md"))))
        window.show_archive()
        preview = window.archive_drawer.preview
        self.assertEqual(preview.font().pointSizeF(), DOCUMENT_POINT_SIZE + 2)

        # Zoomed again in the drawer, it comes back at that size
        preview.zoomIn()
        window.archive_drawer.unarchive("c.md")
        self.assertEqual(stored_zoom(self.settings, self.path("sub/c.md")), 3)
        self.assertFalse(self.settings.contains(zoom_key(self.path("archive/c.md"))))
        self.assertEqual(window.current_tab().ensure_browser().font().pointSizeF(),
                         DOCUMENT_POINT_SIZE + 3)

    def test_unsaved_document_zooms_and_keeps_it_once_saved(self):
        window = self.open()
        window.new_document()
        tab = window.current_tab()
        self.assertIsNone(tab.file_path)
        browser = tab.ensure_browser()
        browser.zoomIn()
        browser.zoomIn()
        self.assertEqual(browser.zoom_offset(), 2)
        window.adopt_saved_path(tab, self.path("new.md"))
        self.assertEqual(stored_zoom(self.settings, self.path("new.md")), 2)

    def test_zoom_follows_several_archived_together(self):
        window = self.open()
        tabs = [self.tab(window, name) for name in ("a.md", "b.md")]
        for tab in tabs:
            tab.zoom(1)
        window.archive_tabs(tabs)
        for name in ("a.md", "b.md"):
            self.assertEqual(stored_zoom(self.settings, self.path(f"archive/{name}")), 1)


if __name__ == "__main__":
    unittest.main()
