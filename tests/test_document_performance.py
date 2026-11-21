"""Regression checks for the document lifecycle. Run with PYTHONPATH=src."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import QApplication

from mdview.window import MarkdownViewer


class DocumentPerformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        for name in ("a.md", "b.md", "c.md"):
            (self.folder / name).write_text("🌱\nhello", encoding="utf-8")
        settings = QSettings(str(self.folder / "settings.ini"), QSettings.Format.IniFormat)
        with patch("mdview.window.QSettings", return_value=settings):
            self.window = MarkdownViewer(str(self.folder))
        self.addCleanup(self.window.deleteLater)

    def test_lazy_views_and_archive_lookup(self):
        tabs = self.window.document_tabs()
        self.assertEqual(sum(tab.browser is not None for tab in tabs), 1)
        self.window.change_theme("Light")
        self.window.select_tab(2)
        self.assertEqual(sum(tab.browser is not None for tab in tabs), 2)
        self.assertTrue(all(tab.editor is None for tab in tabs))
        store = self.window.archive_store
        self.assertTrue(store.archive("c.md"))
        with patch.object(store, "names", wraps=store.names) as names:
            self.assertEqual(self.window.list_docs()[0], ["a.md", "b.md"])
            names.assert_called_once()

    def test_restoring_saved_text_and_undo(self):
        self.window.toggle_edit_mode()
        tab = self.window.current_tab()
        editor = tab.editor
        cursor = editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        editor.setTextCursor(cursor)
        with patch.object(editor, "toPlainText", side_effect=AssertionError("full copy")):
            editor.insertPlainText("\n🌻")
            self.assertTrue(tab.is_dirty())
            editor.undo()
            self.assertFalse(tab.is_dirty())
            editor.redo()
            cursor = editor.textCursor()
            cursor.deletePreviousChar()
            cursor.deletePreviousChar()
            self.assertFalse(tab.is_dirty())
            cursor.deletePreviousChar()
            cursor.insertText("X")
            self.assertTrue(tab.is_dirty())
            cursor.deletePreviousChar()
            cursor.insertText("o")
            self.assertFalse(tab.is_dirty())
            tab.highlighter.set_theme(False)
            self.assertFalse(tab.is_dirty())

    def test_save_preview_and_external_write(self):
        self.window.toggle_edit_mode()
        tab = self.window.current_tab()
        tab.editor.insertPlainText("saved ")
        with patch.object(self.window, "render_markdown", wraps=self.window.render_markdown) as render:
            self.window.save_current_file()
            tab.editor.undo()
            self.assertTrue(tab.is_dirty())
            tab.editor.redo()
            self.assertFalse(tab.is_dirty())
            render.assert_not_called()
            self.window.toggle_edit_mode()
            self.window.handle_fs_change({tab.file_path}, False)
            render.assert_called_once()
            Path(tab.file_path).write_text("external", encoding="utf-8")
            self.window.handle_fs_change({tab.file_path}, False)
            self.assertEqual(render.call_count, 2)
            self.assertEqual(tab.rendered_source, "external")

    def test_large_preview_completes_with_document_wide_references(self):
        path = self.folder / "b.md"
        source = ("# Start\n\nSee [the end][ref].\n\n" + "A paragraph.\n\n" * 1600
                  + "Final passage\n\n[ref]: https://example.org/")
        path.write_text(source, encoding="utf-8")
        self.window.select_tab(2)
        browser = self.window.current_tab().browser
        self.assertIn("Start", browser.toPlainText())
        self.assertNotIn("Final passage", browser.toPlainText())
        # A search before the worker finishes must include the entire file.
        self.window.search_bar.input.setText("Final passage")
        self.assertEqual(browser.textCursor().selectedText(), "Final passage")
        self.assertIn('href="https://example.org/"', browser.toHtml())

    def test_refresh_supersedes_pending_preview(self):
        path = self.folder / "b.md"
        path.write_text("Old content\n\n" * 1600, encoding="utf-8")
        self.window.select_tab(2)
        browser = self.window.current_tab().browser
        browser._check_loading()  # Start the worker before replacing its input.
        path.write_text("Replacement", encoding="utf-8")
        self.window.handle_fs_change({str(path)}, False)
        browser.finish_loading()
        self.assertEqual(browser.toPlainText(), "Replacement")

    def test_editor_follows_document_zoom(self):
        from PyQt6.QtCore import QPoint, QPointF, Qt
        from PyQt6.QtGui import QWheelEvent

        def ctrl_wheel(widget, delta):
            QApplication.sendEvent(widget, QWheelEvent(
                QPointF(4, 4), QPointF(4, 4), QPoint(), QPoint(0, delta),
                Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                Qt.ScrollPhase.ScrollUpdate, False))

        tab = self.window.current_tab()
        browser = tab.browser
        base = tab.ensure_editor().font().pointSizeF()
        ctrl_wheel(browser.viewport(), 120)
        ctrl_wheel(browser.viewport(), 120)
        tab.set_editing(True)
        self.assertEqual(tab.editor.font().pointSizeF(), base + 2)
        # Zooming while editing carries back to the preview and is saved
        ctrl_wheel(tab.editor.viewport(), -120)
        self.assertEqual(tab.editor.font().pointSizeF(), base + 1)
        self.assertEqual(browser.zoom_offset(), 1)
        tab.set_editing(False)
        self.assertEqual(browser.zoom_offset(), 1)

    def test_document_zoom_survives_restart(self):
        from PyQt6.QtCore import QPoint, QPointF, Qt
        from PyQt6.QtGui import QWheelEvent

        browser = self.window.current_tab().browser
        initial = browser.font().pointSizeF()
        event = QWheelEvent(QPointF(4, 4), QPointF(4, 4), QPoint(), QPoint(0, 120),
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                            Qt.ScrollPhase.ScrollUpdate, False)
        QApplication.sendEvent(browser.viewport(), event)
        zoomed = browser.font().pointSizeF()
        self.assertGreater(zoomed, initial)
        self.window.settings.sync()
        settings = QSettings(self.window.settings.fileName(), QSettings.Format.IniFormat)
        with patch("mdview.window.QSettings", return_value=settings):
            reopened = MarkdownViewer(str(self.folder))
        self.addCleanup(reopened.deleteLater)
        self.assertEqual(reopened.current_tab().browser.document().defaultFont().pointSizeF(), zoomed)
        reopened.change_theme("Dark")
        self.assertEqual(reopened.current_tab().browser.font().pointSizeF(), zoomed)
        reopened.select_tab(2)
        self.assertEqual(reopened.current_tab().browser.font().pointSizeF(), initial)
