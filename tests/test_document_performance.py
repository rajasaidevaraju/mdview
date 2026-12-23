"""Regression checks for the document lifecycle. Run with PYTHONPATH=src."""

import os
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings, QTimer
from PyQt6.QtTest import QSignalSpy, QTest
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
        store.archive("c.md")
        self.assertTrue((self.folder / "archive" / "c.md").exists())
        self.assertEqual(self.window.list_docs()[0], ["a.md", "b.md"])

    def test_ctrl_plus_and_minus_zoom_both_views(self):
        from PyQt6.QtCore import Qt
        self.window.show()
        QTest.qWaitForWindowExposed(self.window)
        tab = self.window.current_tab()
        ctrl = Qt.KeyboardModifier.ControlModifier
        QTest.keyClick(self.window, Qt.Key.Key_Equal, ctrl)
        QTest.keyClick(self.window, Qt.Key.Key_Plus, ctrl)
        self.assertEqual(tab.browser.zoom_offset(), 2)
        self.window.toggle_edit_mode()
        self.assertEqual(tab.editor.zoom_offset(), 2)
        QTest.keyClick(self.window, Qt.Key.Key_Minus, ctrl)
        self.assertEqual(tab.editor.zoom_offset(), 1)
        self.assertEqual(tab.browser.zoom_offset(), 1)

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
        from mdview.render import convert_markdown

        release = Event()

        def slow_render(*args):
            if not release.wait(5):
                raise AssertionError("Search blocked the event loop")
            return convert_markdown(*args)

        self.window.show()
        with patch("mdview.browser.convert_markdown", side_effect=slow_render):
            self.window.select_tab(2)
            browser = self.window.current_tab().browser
            self.assertIn("Start", browser.toPlainText())
            self.assertNotIn("Final passage", browser.toPlainText())
            ready = QSignalSpy(browser.preview_ready)
            search = self.window.search_bar
            search.show_bar()
            search.input.setText("Start")
            search.input.setText("Final passage")
            self.assertEqual(search.count_label.text(), "Searching…")
            # Only the GUI event loop can release the worker.
            QTimer.singleShot(10, release.set)
            self.assertTrue(ready.wait(5000))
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

    def test_failed_save_preserves_file_and_buffer(self):
        self.window.toggle_edit_mode()
        tab = self.window.current_tab()
        path = Path(tab.file_path)
        original = path.read_bytes()
        tab.editor.insertPlainText("edit")
        with patch("mdview.textfiles.os.replace", side_effect=OSError("disk full")), \
                patch.object(self.window, "message"):
            self.assertFalse(self.window.save_tab(tab))
        self.assertEqual(path.read_bytes(), original)
        self.assertTrue(tab.is_dirty())
        self.assertFalse(list(self.folder.glob(".mdview-*.tmp")))

    def test_external_edit_conflict_choices(self):
        self.window.toggle_edit_mode()
        tab = self.window.current_tab()
        path = Path(tab.file_path)
        tab.editor.insertPlainText("local")
        path.write_text("external")
        with patch("mdview.window.ask_save_conflict", return_value="cancel"):
            self.assertFalse(self.window.save_tab(tab))
        self.assertTrue(tab.is_dirty())
        self.assertEqual(path.read_text(), "external")
        with patch("mdview.window.ask_save_conflict", return_value="discard"):
            self.assertFalse(self.window.save_tab(tab))
        self.assertEqual(tab.editor.toPlainText(), "external")
        self.assertFalse(tab.is_dirty())
        tab.editor.insertPlainText("local")
        path.write_text("another change")
        with patch("mdview.window.ask_save_conflict", return_value="save"):
            self.assertTrue(self.window.save_tab(tab))
        self.assertEqual(path.read_text(), tab.editor.toPlainText())

    def test_new_document_name_collision_and_retry(self):
        self.window.new_document()
        tab = self.window.current_tab()
        tab.editor.insertPlainText("draft")
        occupied = self.folder / "a.md"
        original = occupied.read_bytes()
        fresh = self.folder / "fresh.md"
        with patch.object(self.window, "choose_file_path", side_effect=[str(occupied), str(fresh)]), \
                patch.object(self.window, "message"):
            self.assertFalse(self.window.save_tab(tab))
            self.assertIsNone(tab.file_path)
            self.assertEqual(tab.title, "untitled")
            self.assertTrue(tab.is_dirty())
            self.assertEqual(occupied.read_bytes(), original)
            self.assertTrue(self.window.save_tab(tab))
        self.assertEqual(tab.file_path, str(fresh))
        self.assertEqual(fresh.read_text(), "draft")

    def test_cancel_folder_switch_preserves_startup_folder(self):
        destination = self.folder / "other"
        destination.mkdir()
        self.window.settings.setValue("docs_path", str(self.folder))
        self.window.toggle_edit_mode()
        self.window.current_tab().editor.insertPlainText("draft")
        with patch("mdview.window.QFileDialog.getExistingDirectory", return_value=str(destination)), \
                patch.object(self.window, "ask_to_save", side_effect=["cancel", "discard"]):
            self.window.choose_folder()
            self.assertEqual(self.window.settings.value("docs_path"), str(self.folder))
            self.assertEqual(self.window.docs_path, str(self.folder))
            self.window.choose_folder()
        self.assertEqual(self.window.settings.value("docs_path"), str(destination))

    def test_saves_through_symlink(self):
        target = self.folder / "original.txt"
        target.write_text("original")
        link = self.folder / "a.md"
        link.unlink()
        try:
            link.symlink_to(target)
        except OSError:
            if os.name != "nt":
                raise
            self.skipTest("Windows allows links only to administrators and developers")
        self.window.toggle_edit_mode()
        tab = self.window.current_tab()
        tab.editor.insertPlainText("local ")
        self.assertTrue(self.window.save_tab(tab))
        self.assertTrue(link.is_symlink())
        self.assertEqual(target.read_text(), "local original")

    def test_editor_follows_document_zoom(self):
        from PyQt6.QtCore import QPoint, QPointF, Qt
        from PyQt6.QtGui import QWheelEvent

        from mdview.zoom import APPLY_INTERVAL_MS

        def ctrl_wheel(widget, delta):
            QApplication.sendEvent(widget, QWheelEvent(
                QPointF(4, 4), QPointF(4, 4), QPoint(), QPoint(0, delta),
                Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                Qt.ScrollPhase.ScrollUpdate, False))
            # Wheel zoom is applied at most once per interval
            QTest.qWait(APPLY_INTERVAL_MS + 20)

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
