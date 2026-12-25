"""File formats, theme following, view memory and links. Run with PYTHONPATH=src."""

import errno
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QPoint, QPointF, QSettings, QSize, Qt, QUrl
from PyQt6.QtGui import QTextDocument, QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from mdview import textfiles, window as window_module
from mdview.browser import STRAY_WIDTH, MarkdownBrowser
from mdview.highlighter import MarkdownHighlighter
from mdview.icons import svg_pixmap
from mdview.render import convert_markdown
from mdview.styles import markdown_css
from mdview.textfiles import in_format_of, read_text, write_atomic
from mdview.theme import theme_colors
from mdview.window import MAX_VIEWS, MarkdownViewer


class FileFormatTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "a.md"

    def save(self, text):
        write_atomic(str(self.path), in_format_of(str(self.path), text))
        return self.path.read_bytes()

    def test_windows_line_endings_and_mark_survive_a_save(self):
        self.path.write_bytes(b"\xef\xbb\xbf# T\r\n\r\nx\r\n")
        text = read_text(str(self.path))
        self.assertEqual(text, "# T\n\nx\n")
        self.assertEqual(self.save(text + "y\n"), b"\xef\xbb\xbf# T\r\n\r\nx\r\ny\r\n")

    def test_unix_files_are_left_alone(self):
        self.path.write_bytes(b"a\nb\nodd\r\n")
        self.assertEqual(self.save("a\nb\n"), b"a\nb\n")

    def test_new_file_gets_ordinary_permissions(self):
        write_atomic(str(self.path), "x", expected_version=None)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o666 & ~textfiles._UMASK)

    def test_new_file_without_hard_links(self):
        with patch("mdview.textfiles.os.link", side_effect=OSError(errno.EPERM, "no")):
            write_atomic(str(self.path), "x", expected_version=None)
            self.assertEqual(self.path.read_text(), "x")
            with self.assertRaises(FileExistsError):
                write_atomic(str(self.path), "y", expected_version=None)
        self.assertEqual(self.path.read_text(), "x")
        self.assertEqual(os.listdir(self.path.parent), ["a.md"])


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / "docs"
        (self.folder / "sub").mkdir(parents=True)
        long = "".join(f"line {i}\n\n" for i in range(200))
        for i in range(MAX_VIEWS + 3):
            (self.folder / f"d{i:02}.md").write_text(f"# d{i}\n\n{long}## End part\n\n{long}")
        (self.folder / "sub" / "in.md").write_text("[go](../d01.md#end-part)")
        self.settings_file = str(Path(directory.name) / "s.ini")
        self.window = self.open_window()

    def open_window(self):
        settings = QSettings(self.settings_file, QSettings.Format.IniFormat)
        with patch("mdview.window.QSettings", return_value=settings):
            window = MarkdownViewer(str(self.folder))
        self.addCleanup(self.destroy, window)
        return window

    @staticmethod
    def destroy(window):
        # At once: with no event loop running, deleteLater alone leaves every
        # window alive, and each new one restyles them all
        window.deleteLater()
        QApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete.value)

    def tab(self, name):
        return next(t for t in self.window.document_tabs() if t.file_path.endswith(name))

    def show(self, name):
        tab = self.tab(name)
        self.window.show_document(tab)
        QTest.qWait(20)
        return tab

    def test_old_views_are_freed_and_come_back_where_they_were(self):
        self.window.show()
        first = self.show("d00.md")
        first.browser.verticalScrollBar().setValue(1500)
        for i in range(1, MAX_VIEWS + 1):
            self.show(f"d{i:02}.md")
        self.assertIsNone(first.browser)
        self.assertEqual(sum(t.browser is not None for t in self.window.document_tabs()),
                         MAX_VIEWS)
        self.show("d00.md")
        self.assertIs(first.stack.currentWidget(), first.browser)
        self.assertEqual(first.browser.verticalScrollBar().value(), 1500)

    def test_a_view_being_edited_is_kept(self):
        self.window.show()
        first = self.show("d00.md")
        self.window.toggle_edit_mode()
        first.editor.insertPlainText("mine ")
        for i in range(1, MAX_VIEWS + 2):
            self.show(f"d{i:02}.md")
        self.assertTrue(first.is_dirty())
        self.assertTrue(first.editor.toPlainText().startswith("mine "))
        first.revert()

    def test_link_opens_the_document_at_its_heading(self):
        self.window.show()
        tab = self.show("in.md")
        with patch("mdview.browser.QDesktopServices.openUrl") as outside:
            tab.browser._on_anchor_clicked(QUrl("../d01.md#end-part"))
            QTest.qWait(50)
            outside.assert_not_called()
            target = self.window.current_tab()
            self.assertTrue(target.file_path.endswith("d01.md"))
            self.assertGreater(target.browser.verticalScrollBar().value(), 1000)
            target.browser._on_anchor_clicked(QUrl("elsewhere.txt"))
            outside.assert_called_once()

    def test_closed_folder_stays_closed_on_refresh(self):
        self.show("in.md")
        self.assertIn("sub", self.window.explorer.expanded)
        self.window.explorer.collapse_all()
        self.window.load_docs()
        self.assertFalse(self.window.explorer.item_for_folder("sub").isExpanded())
        self.show("d00.md")
        self.show("in.md")
        self.assertTrue(self.window.explorer.item_for_folder("sub").isExpanded())

    def test_system_theme_is_followed_only_when_chosen(self):
        was = self.window.is_dark
        with patch.object(window_module, "effective_dark_mode",
                          side_effect=lambda mode: {"Dark": True, "Light": False}.get(mode, not was)):
            self.window.system_theme_changed()
            QTest.qWait(10)
            self.assertEqual(self.window.is_dark, not was)
            self.window.change_theme("Dark" if was else "Light")
            self.window.system_theme_changed()
            QTest.qWait(10)
            self.assertEqual(self.window.is_dark, was)

    def test_wheel_does_not_switch_the_theme(self):
        picker = self.window.theme_combo
        mode = picker.mode()
        for delta in (120, -120):
            self.app.sendEvent(picker, QWheelEvent(
                QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, delta),
                Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                Qt.ScrollPhase.NoScrollPhase, False))
        self.assertEqual(picker.mode(), mode)

    def test_ctrl_0_resets_zoom_in_both_views(self):
        self.window.show()
        tab = self.show("d00.md")
        self.window.zoom_in()
        QTest.keyClick(self.window, Qt.Key.Key_0, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(tab.browser.zoom_offset(), 0)
        self.window.toggle_edit_mode()
        self.window.zoom_in()
        self.window.reset_zoom()
        self.assertEqual((tab.editor.zoom_offset(), tab.browser.zoom_offset()), (0, 0))

    def test_window_size_is_remembered(self):
        self.window.resize(700, 600)
        self.window.close()
        # Never larger than the screen it opens on
        screen = self.app.primaryScreen().availableSize()
        self.assertEqual(self.open_window().size(), QSize(700, 600).boundedTo(screen))

    def test_file_put_in_the_archive_by_hand_is_noticed(self):
        archive = self.folder / "archive"
        archive.mkdir()
        self.window.handle_fs_change(set(), True)
        self.assertIn(str(archive), self.window.watcher.watcher.directories())
        (archive / "x.md").write_text("x")
        self.window.handle_fs_change(set(), True)
        self.assertEqual(self.window.archive_store.names(), {"x.md"})


class PageLookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def page(self, markdown, width=700):
        colors = theme_colors(True)
        browser = MarkdownBrowser()
        self.addCleanup(browser.deleteLater)
        browser.apply_code_colors("#111111", "#222222", "#ff0000")
        browser.resize(width, 500)
        browser.show()
        browser.setHtml(convert_markdown(markdown, markdown_css(colors, True), "#ffffff"))
        browser.document().documentLayout().documentSize()
        self.app.processEvents()
        return browser

    def test_inline_code_gets_chips_and_fenced_code_does_not(self):
        browser = self.page("a `b` c\n\n```\nx = 1\n```\n\n> q `w`\n\n|h|i|\n|-|-|\n|`1`|`2`|")
        self.assertEqual(len(browser.inline_code_rects()), 4)
        chip = browser.inline_code_rects()[0].center().toPoint()
        self.assertEqual(browser._copy_target_at(chip)[1], "b")
        self.assertEqual(len(browser.quote_bars()), 1)

    def test_wrapped_code_gets_a_chip_per_line(self):
        self.assertGreater(len(self.page("`" + "word " * 60 + "`").inline_code_rects()), 1)

    def test_only_visible_chips_are_measured(self):
        browser = self.page("`x` y\n\n" * 500)
        self.assertLess(len(browser.inline_code_rects()), 40)
        browser.verticalScrollBar().setValue(3000)
        rects = browser.inline_code_rects()
        self.assertTrue(rects and rects[0].top() < 40 and rects[-1].bottom() > 440)

    def test_a_rounded_up_table_shows_no_sideways_scroll_bar(self):
        table = "|" + "heading|" * 12 + "\n|" + "-|" * 12 + "\n|" + "value|" * 12
        strays = 0
        for width in range(855, 875):
            browser = self.page(table + "\n\npara" * 60, width)
            overflow = browser.horizontalScrollBar().maximum()
            strays += 0 < overflow <= STRAY_WIDTH
            self.assertEqual(browser.horizontalScrollBar().isVisible(), overflow > STRAY_WIDTH)
        self.assertGreater(strays, 0)
        self.assertTrue(self.page(table, 450).horizontalScrollBar().isVisible())


class BulletTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.browser = MarkdownBrowser()
        self.addCleanup(self.browser.close)
        self.browser.apply_marker_color("#ff0000")
        self.browser.resize(400, 300)
        self.browser.setHtml("<ul><li>one</li><li>two<ul><li>in</li></ul></li><li>three</li></ul>")
        self.browser.show()
        self.app.processEvents()

    def margin(self):
        """The strip left of the outer items' text, where their bullets are."""
        layout = self.browser.document().begin().layout()
        left = layout.position().x() + layout.lineAt(0).naturalTextRect().left()
        return self.browser.viewport().grab().toImage().copy(0, 0, int(left) - 1, 300)

    def test_selecting_a_list_leaves_its_bullets_alone(self):
        before = self.margin()
        self.assertEqual(len(self.browser.bullets()), 4)
        self.browser.selectAll()
        self.assertEqual(self.margin(), before)

    def test_a_copied_list_keeps_its_bullets(self):
        self.browser.selectAll()
        mime = self.browser.createMimeDataFromSelection()
        self.assertIn("<ul", mime.html())
        self.assertEqual(bytes(mime.data("text/markdown")).decode().split("\n")[:4],
                         ["- one", "- two", "  - in", "- three"])


class WindowCornerTests(unittest.TestCase):
    def test_corners_are_round_unless_the_window_fills_the_screen(self):
        self.app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.md").write_text("# a")
            settings = QSettings(folder + "/s.ini", QSettings.Format.IniFormat)
            with patch("mdview.window.QSettings", return_value=settings):
                window = MarkdownViewer(folder)
            self.addCleanup(window.deleteLater)

            def alphas():
                self.app.processEvents()
                image = window.grab().toImage()
                right, bottom = image.width() - 1, image.height() - 1
                return ([image.pixelColor(x, y).alpha() for x in (0, right) for y in (0, bottom)],
                        [image.pixelColor(x, y).alpha() for x in range(12, right - 11, 9)
                         for y in range(0, bottom, 9)])
            window.show()
            window.resize(900, 600)
            corners, inside = alphas()
            self.assertEqual(corners, [0] * 4)
            self.assertEqual(set(inside), {255})
            for fill in (window.showMaximized, window.showFullScreen):
                fill()
                self.assertEqual(alphas()[0], [255] * 4)
                window.showNormal()
                self.assertEqual(alphas()[0], [0] * 4)


class IconTests(unittest.TestCase):
    def test_icons_fill_their_box_on_a_scaled_screen(self):
        self.app = QApplication.instance() or QApplication([])
        for ratio in (1.0, 1.5, 2.0):
            image = svg_pixmap("cancel", "#ff0000", 20, ratio).toImage()
            # The cross runs corner to corner, so its centre is painted, and
            # its lower right arm mirrors the upper left one
            side = image.width()
            for part in (0.3, 0.5, 0.7):
                at = int(side * part)
                self.assertGreater(image.pixelColor(at, at).alpha(), 100, (ratio, part))
            self.assertEqual(image.pixelColor(side // 2, side // 5).alpha(), 0)


class HighlighterTests(unittest.TestCase):
    def test_a_fence_inside_a_longer_one_stays_code(self):
        self.app = QApplication.instance() or QApplication([])
        document = QTextDocument()
        highlighter = MarkdownHighlighter(document)
        document.setPlainText("````md\n```\nx\n```\n````\nout\n~~~\n```\n~~~\n```a``` b\nend")
        highlighter.rehighlight()
        block, inside = document.begin(), []
        while block.isValid():
            inside.append(block.userState() > 0)
            block = block.next()
        self.assertEqual(inside, [True] * 4 + [False] * 2 + [True] * 2 + [False] * 3)


class TableTests(unittest.TestCase):
    def test_rows_under_the_pointer_are_found_below_the_header(self):
        QApplication.instance() or QApplication([])
        colors = theme_colors(True)
        browser = MarkdownBrowser()
        self.addCleanup(browser.close)
        browser.resize(900, 600)
        browser.setHtml(convert_markdown("| A | B |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n",
                                         markdown_css(colors, True), "#ffffff"))
        browser.show()
        QApplication.processEvents()

        rect, columns, rows = browser.table_shapes()[0]
        self.assertEqual((len(columns), len(rows)), (1, 2))
        x = int(rect.center().x())
        self.assertIsNone(browser.table_row_at(QPoint(x, int(rect.top()) + 5)))
        first = browser.table_row_at(QPoint(x, int(rows[0]) + 5))
        second = browser.table_row_at(QPoint(x, int(rows[1]) + 5))
        self.assertLess(first.top(), second.top())
        self.assertIsNone(browser.table_row_at(QPoint(x, int(rect.bottom()) + 20)))


if __name__ == "__main__":
    unittest.main()
