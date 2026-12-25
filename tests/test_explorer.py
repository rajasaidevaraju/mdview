"""The explorer: subfolders as groups of documents. Run with PYTHONPATH=src."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QMimeData, QPointF, QSettings, Qt
from PyQt6.QtGui import QDropEvent, QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from mdview.explorer import DOCUMENT, FOLDER, KIND, PAYLOAD, STARRED
from mdview.window import MarkdownViewer


def fake_trash(path):
    """Stands in for the real trash, which would collect test files."""
    try:
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
    except OSError:
        return False, ""
    return True, ""


class ExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / "docs"
        for rel in ("b.md", "A.md", "guides/setup.md", "guides/deep/notes.md",
                    "Zeta/z.md", ".hidden/secret.md", "archive/old.md"):
            path = self.folder / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"# {rel}", encoding="utf-8")
        (self.folder / "empty").mkdir()
        self.settings_file = str(Path(directory.name) / "settings.ini")
        self.window = self.open_window()
        trash = patch("mdview.window.QFile.moveToTrash", side_effect=fake_trash)
        trash.start()
        self.addCleanup(trash.stop)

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

    def rels(self):
        return [self.window.relpath(t.file_path) for t in self.window.document_tabs()
                if t.file_path]

    def tab(self, rel):
        path = self.window.abs_path(rel)
        return next(t for t in self.window.document_tabs() if t.file_path == path)

    def tree_rows(self):
        """Every row of the tree, depth first, as (depth, kind, label)."""
        rows = []

        def visit(item, depth):
            for i in range(item.childCount()):
                child = item.child(i)
                rows.append((depth, child.data(0, KIND), child.text(0)))
                visit(child, depth + 1)
        visit(self.window.explorer.tree.invisibleRootItem(), 0)
        return rows

    def test_folders_first_then_documents_without_archive_or_hidden(self):
        files, folders, problem = self.window.scan_docs()
        self.assertIsNone(problem)
        self.assertEqual(folders, ["empty", "guides", "guides/deep", "Zeta"])
        self.assertEqual(files, ["guides/deep/notes.md", "guides/setup.md",
                                 "Zeta/z.md", "A.md", "b.md"])
        self.assertEqual(self.rels(), files)
        self.assertEqual(self.tree_rows(), [
            (0, FOLDER, "empty"),
            (0, FOLDER, "guides"),
            (1, FOLDER, "deep"),
            (2, DOCUMENT, "notes"),
            (1, DOCUMENT, "setup"),
            (0, FOLDER, "Zeta"),
            (1, DOCUMENT, "z"),
            (0, DOCUMENT, "A"),
            (0, DOCUMENT, "b"),
        ])

    def test_picking_a_document_in_the_tree_shows_it(self):
        tab = self.tab("guides/setup.md")
        item = self.window.explorer.item_for_tab(tab)
        self.window.explorer.tree.setCurrentItem(item)
        self.assertIs(self.window.current_tab(), tab)
        # And the other way round: Ctrl+1 picks the first document, in the tree too
        self.window.select_tab(1)
        current = self.window.explorer.tree.currentItem()
        self.assertIs(current.data(0, PAYLOAD), self.tab("guides/deep/notes.md"))

    def test_move_keeps_unsaved_edits_and_zoom(self):
        tab = self.tab("b.md")
        self.window.tabs.setCurrentWidget(tab)
        self.window.toggle_edit_mode()
        tab.editor.setPlainText("changed")
        self.assertTrue(tab.is_dirty())
        self.window.move_item(DOCUMENT, tab, "guides")
        self.assertFalse((self.folder / "b.md").exists())
        self.assertTrue((self.folder / "guides" / "b.md").exists())
        self.assertIs(self.tab("guides/b.md"), tab)
        self.assertTrue(tab.is_dirty())
        # Saving writes to its new home without a spurious conflict
        self.assertTrue(self.window.save_tab(tab))
        self.assertEqual((self.folder / "guides" / "b.md").read_text(), "changed")
        self.assertFalse((self.folder / "b.md").exists())

    def test_move_refuses_a_name_clash(self):
        (self.folder / "guides" / "b.md").write_text("other", encoding="utf-8")
        self.window.load_docs()
        with patch.object(self.window, "message") as message:
            self.window.move_item(DOCUMENT, self.tab("b.md"), "guides")
        message.assert_called_once()
        self.assertEqual((self.folder / "guides" / "b.md").read_text(), "other")
        self.assertTrue((self.folder / "b.md").exists())

    def test_folder_cannot_move_into_itself(self):
        tree = self.window.explorer.tree
        guides = self.window.explorer.item_for_folder("guides")
        self.assertFalse(tree.can_drop(guides, "guides/deep"))
        self.assertFalse(tree.can_drop(guides, "guides"))
        self.assertFalse(tree.can_drop(guides, ""))  # already at the top
        self.assertTrue(tree.can_drop(guides, "Zeta"))

    def test_moving_a_folder_carries_its_documents(self):
        notes = self.tab("guides/deep/notes.md")
        self.window.move_item(FOLDER, "guides/deep", "Zeta")
        self.assertTrue((self.folder / "Zeta" / "deep" / "notes.md").exists())
        self.assertIs(self.tab("Zeta/deep/notes.md"), notes)
        self.assertIn("Zeta", self.window.explorer.expanded)

    def test_rename_folder_keeps_tabs_and_open_state(self):
        setup = self.tab("guides/setup.md")
        self.window.explorer.expanded |= {"guides", "guides/deep"}
        with patch("mdview.window.ask_folder_name", return_value="howto"):
            self.window.rename_folder("guides")
        self.assertTrue((self.folder / "howto" / "setup.md").exists())
        self.assertIs(self.tab("howto/setup.md"), setup)
        self.assertEqual(self.window.explorer.expanded, {"howto", "howto/deep"})

    def test_new_folder_names_are_checked(self):
        with patch("mdview.window.ask_folder_name",
                   side_effect=["archive", ".x", "guides", "notes", None]) as ask:
            self.window.new_folder("")
        problems = [call.args[4] for call in ask.call_args_list[1:4]]
        self.assertTrue(all(problems))
        self.assertTrue((self.folder / "notes").is_dir())
        self.assertIn("notes", self.window._folders)

    def test_new_document_saves_into_the_picked_folder(self):
        self.window.explorer.select_folder("guides")
        self.window.new_document()
        tab = self.window.current_tab()
        self.assertIsNone(tab.file_path)
        # Never-saved documents head the list
        self.assertIs(self.window.document_tabs()[0], tab)
        tab.editor.setPlainText("fresh")
        with patch("mdview.window.ask_save_name", return_value="fresh") as ask:
            self.assertTrue(self.window.save_tab(tab))
        self.assertEqual(ask.call_args.args[5], "guides")
        self.assertEqual((self.folder / "guides" / "fresh.md").read_text(), "fresh")
        self.assertIs(self.tab("guides/fresh.md"), tab)

    def test_rename_stays_in_its_folder(self):
        with patch("mdview.window.ask_rename", return_value="start"):
            self.window.rename_tab(self.tab("guides/setup.md"))
        self.assertTrue((self.folder / "guides" / "start.md").exists())
        self.assertFalse((self.folder / "start.md").exists())

    def test_archive_from_a_folder_returns_there(self):
        self.window.archive_tab(self.tab("guides/setup.md"))
        self.assertTrue((self.folder / "archive" / "setup.md").exists())
        self.assertNotIn("guides/setup.md", self.rels())
        store = self.window.archive_store
        self.assertEqual(store.origin("setup.md"), "guides")
        # Its name is held in its own folder only
        self.assertTrue(store.reserves("guides", "setup.md"))
        self.assertFalse(store.reserves("", "setup.md"))
        self.window.toggle_archive()
        drawer = self.window.archive_drawer
        drawer.rebuild(select="setup.md")
        drawer.unarchive_selected()
        self.assertTrue((self.folder / "guides" / "setup.md").exists())
        self.assertEqual(self.window.relpath(self.window.current_tab().file_path),
                         "guides/setup.md")

    def test_delete_folder_trashes_it_and_its_documents(self):
        setup = self.tab("guides/setup.md")
        self.window.tabs.setCurrentWidget(setup)
        self.window.toggle_edit_mode()
        setup.editor.setPlainText("unsaved")
        with patch("mdview.window.ask_delete_folder", return_value=True) as ask:
            self.window.delete_folder("guides")
        self.assertEqual(ask.call_args.args[2], 2)
        self.assertTrue(ask.call_args.args[5])
        self.assertFalse((self.folder / "guides").exists())
        self.assertNotIn("guides", self.window._folders)
        self.assertFalse(any(r.startswith("guides/") for r in self.rels()))

    def test_new_files_in_subfolders_are_picked_up(self):
        (self.folder / "empty" / "new.md").write_text("x", encoding="utf-8")
        self.window.handle_fs_change(set(), True)
        self.assertIn("empty/new.md", self.rels())
        (self.folder / "more").mkdir()
        self.window.handle_fs_change(set(), True)
        self.assertIn("more", self.window._folders)

    def test_last_document_and_open_folders_are_remembered(self):
        self.window.tabs.setCurrentWidget(self.tab("guides/deep/notes.md"))
        self.assertEqual(self.window.explorer.expanded, {"guides", "guides/deep"})
        again = self.open_window()
        self.assertEqual(again.relpath(again.current_tab().file_path),
                         "guides/deep/notes.md")
        self.assertEqual(again.explorer.expanded, {"guides", "guides/deep"})

    def test_explorer_toggle_is_remembered(self):
        self.window.show()
        self.assertTrue(self.window.explorer.isVisible())
        self.window.toggle_explorer()
        self.assertFalse(self.window.explorer.isVisible())
        again = self.open_window()
        again.show()
        self.assertFalse(again.explorer.isVisible())
        self.window.hide()
        again.hide()

    # --- Arranging documents by dragging ---

    def test_dragging_puts_a_document_in_front_of_another(self):
        self.window.reorder_document(self.tab("b.md"), "", self.tab("A.md"))
        self.assertEqual(self.rels()[-2:], ["b.md", "A.md"])
        self.assertEqual(self.tree_rows()[-2:], [(0, DOCUMENT, "b"), (0, DOCUMENT, "A")])
        # Remembered, and new files follow the arranged ones
        (self.folder / "0-new.md").write_text("x", encoding="utf-8")
        again = self.open_window()
        rels = [again.relpath(t.file_path) for t in again.document_tabs()]
        self.assertEqual(rels[-3:], ["b.md", "A.md", "0-new.md"])

    def test_dropping_between_documents_of_another_folder_moves_it_there(self):
        (self.folder / "guides" / "zz.md").write_text("x", encoding="utf-8")
        self.window.load_docs()
        self.window.reorder_document(self.tab("b.md"), "guides", self.tab("guides/zz.md"))
        self.assertTrue((self.folder / "guides" / "b.md").exists())
        files, _, _ = self.window.scan_docs()
        self.assertEqual([f for f in files if f.startswith("guides/") and "/" not in f[7:]],
                         ["guides/setup.md", "guides/b.md", "guides/zz.md"])

    def test_dropping_on_a_folder_puts_it_at_the_end(self):
        (self.folder / "guides" / "zz.md").write_text("x", encoding="utf-8")
        self.window.load_docs()
        self.window.move_item(DOCUMENT, self.tab("A.md"), "guides")
        files, _, _ = self.window.scan_docs()
        guides = [f for f in files if f.startswith("guides/") and "/" not in f[7:]]
        self.assertEqual(guides, ["guides/setup.md", "guides/zz.md", "guides/A.md"])

    def test_renaming_keeps_a_documents_place(self):
        self.window.reorder_document(self.tab("b.md"), "", self.tab("A.md"))
        with patch("mdview.window.ask_rename", return_value="zebra"):
            self.window.rename_tab(self.tab("b.md"))
        self.assertEqual(self.rels()[-2:], ["zebra.md", "A.md"])

    def test_old_tab_order_stands_until_the_first_drag(self):
        settings = QSettings(self.settings_file, QSettings.Format.IniFormat)
        settings.setValue("tab_order", ["b.md", "Info", "A.md"])
        settings.sync()
        again = self.open_window()
        rels = [again.relpath(t.file_path) for t in again.document_tabs()]
        self.assertEqual(rels[-2:], ["b.md", "A.md"])

    def test_drop_line_only_where_the_order_would_change(self):
        tree = self.window.explorer.tree
        a = self.window.explorer.item_for_tab(self.tab("A.md"))
        b = self.window.explorer.item_for_tab(self.tab("b.md"))
        line = (0, 0)
        tree._dragging = a
        try:
            self.assertFalse(tree.can_drop(a, "", a, line))      # onto itself
            self.assertFalse(tree.can_drop(a, "", b, line))      # just below itself
            self.assertTrue(tree.can_drop(a, "", None, line))    # to the end
            self.assertFalse(tree.can_drop(a, "", None, None))   # its own folder
            self.assertTrue(tree.can_drop(b, "", a, line))
            self.assertTrue(tree.can_drop(a, "guides", None, None))
        finally:
            tree._dragging = None

    def test_a_drag_resting_on_a_document_leaves_it_alone(self):
        # Qt reports a document row "expanded" when a drag rests on it; that
        # once put the document among the open folders, and saving them
        # then crashed the app
        explorer, tree = self.window.explorer, self.window.explorer.tree
        a = explorer.item_for_tab(self.tab("A.md"))
        icon = a.icon(0).cacheKey()
        tree.expand(tree.indexFromItem(a))
        self.assertTrue(all(isinstance(f, str) for f in explorer.expanded))
        self.assertEqual(a.icon(0).cacheKey(), icon)
        self.window.save_expanded_folders()

        # The explorer's own wait opens folders only
        tree._dragging = a
        try:
            tree.rest_on(a)
            self.assertFalse(tree._open_timer.isActive())
            guides = explorer._folder_items["guides"]
            guides.setExpanded(False)
            tree.rest_on(guides)
            self.assertTrue(tree._open_timer.isActive())
            tree._open_rested_folder()
            self.assertTrue(guides.isExpanded())
            self.assertIn("guides", explorer.expanded)
        finally:
            tree._dragging = None
            tree.rest_on(None)

    def click(self, rel, times):
        """Click a row as a person does: Qt reports every second press as a
        double click."""
        tree = self.window.explorer.tree
        item = self.window.explorer.item_for_tab(self.tab(rel))
        pos = tree.visualItemRect(item).center()
        left, none = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
        for i in range(times):
            if i % 2:
                QTest.mouseDClick(tree.viewport(), left, none, pos)
            else:
                QTest.mouseClick(tree.viewport(), left, none, pos)

    def starred(self, window=None):
        window = window or self.window
        return sorted(window.relpath(t.file_path) for t in window.document_tabs()
                      if window.explorer.item_for_tab(t).data(0, STARRED))

    def test_right_click_leaves_the_open_document_alone(self):
        self.window.show()
        self.click("A.md", 1)
        explorer = self.window.explorer
        tree = explorer.tree
        shown = self.window.tabs.currentWidget()
        row = tree.visualItemRect(explorer.item_for_tab(self.tab("b.md"))).center()
        QTest.mouseClick(tree.viewport(), Qt.MouseButton.RightButton, pos=row)
        QTest.mouseDClick(tree.viewport(), Qt.MouseButton.RightButton, pos=row)
        self.assertIs(self.window.tabs.currentWidget(), shown)
        self.assertIs(tree.currentItem(), explorer.item_for_tab(self.tab("A.md")))

    def test_filter_narrows_the_tree_and_leaves_folders_as_they_were(self):
        explorer = self.window.explorer
        opened = set(explorer.expanded)

        def shown(rel):
            item = explorer.item_for_tab(self.tab(rel))
            while item is not None:
                if item.isHidden():
                    return False
                item = item.parent()
            return True

        explorer.filter.setText("SETUP")
        self.assertTrue(shown("guides/setup.md"))
        self.assertFalse(shown("b.md"))
        self.assertFalse(shown("guides/deep/notes.md"))
        self.assertEqual(explorer.expanded, opened)
        # A folder's name brings everything in it
        explorer.filter.setText("guides")
        self.assertTrue(shown("guides/deep/notes.md"))
        self.assertFalse(shown("b.md"))
        explorer.filter.setText("")
        self.assertTrue(shown("b.md"))
        for rel in ("guides", "guides/deep", "Zeta"):
            self.assertEqual(explorer.item_for_folder(rel).isExpanded(), rel in opened, rel)

    def test_a_new_document_is_listed_in_its_folder(self):
        window = self.window
        explorer = window.explorer
        window.new_document("guides")
        tab = window.current_tab()
        item = explorer.item_for_tab(tab)
        folder = explorer.item_for_folder("guides")
        self.assertIs(item.parent(), folder)
        self.assertTrue(folder.isExpanded())
        self.assertEqual(explorer.current_folder(), "guides")
        # A renamed folder takes it along
        window.move_item(FOLDER, "guides", "Zeta")
        self.assertIs(explorer.item_for_tab(tab).parent(),
                      explorer.item_for_folder("Zeta/guides"))
        # At the top level it still goes above everything
        window.new_document("")
        top = explorer.item_for_tab(window.current_tab())
        self.assertIsNone(top.parent())
        self.assertEqual(explorer.tree.indexOfTopLevelItem(top), 0)

    def test_triple_click_stars_and_unstars(self):
        self.window.show()
        self.click("b.md", 2)
        self.window.explorer.tree._double_clicked = None  # as after a pause
        self.assertEqual(self.starred(), [])
        self.click("b.md", 3)
        self.assertEqual(self.starred(), ["b.md"])
        self.assertEqual(self.starred(self.open_window()), ["b.md"])
        self.click("b.md", 3)
        self.assertEqual(self.starred(), [])
        self.assertEqual(self.starred(self.open_window()), [])
        self.click("b.md", 2)
        self.click("A.md", 1)
        self.assertEqual(self.starred(), [])

    def test_stars_follow_moves_and_go_with_deleted_files(self):
        window = self.window
        for rel in ("b.md", "guides/setup.md"):
            window.toggle_star(self.tab(rel))
        window.move_item(FOLDER, "guides", "Zeta")
        window.move_item(DOCUMENT, self.tab("b.md"), "empty")
        self.assertEqual(self.starred(), ["Zeta/guides/setup.md", "empty/b.md"])
        window.archive_tab(self.tab("empty/b.md"))
        self.assertEqual(self.starred(), ["Zeta/guides/setup.md"])
        with patch("mdview.window.ask_delete", return_value=True):
            window.delete_archived("b.md")
        self.assertEqual(window.saved_stars(), {"Zeta/guides/setup.md"})
        with patch("mdview.window.ask_delete_folder", return_value=True):
            window.delete_folder("Zeta")
        self.assertEqual(window.saved_stars(), set())

    def pick(self, rel, modifier=Qt.KeyboardModifier.NoModifier,
             button=Qt.MouseButton.LeftButton):
        tree = self.window.explorer.tree
        item = (self.window.explorer.item_for_folder(rel)
                or self.window.explorer.item_for_tab(self.tab(rel)))
        QTest.mouseClick(tree.viewport(), button, modifier, tree.visualItemRect(item).center())
        tree._double_clicked = None

    def picked(self):
        return [self.window.relpath(t.file_path) for t in self.window.explorer.selected_tabs()]

    def open_rel(self):
        return self.window.relpath(self.window.current_tab().file_path)

    def test_selecting_several(self):
        ctrl, shift = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier
        window, tree = self.window, self.window.explorer.tree
        window.show()
        window.explorer.item_for_folder("guides").setExpanded(True)
        self.pick("guides/setup.md")
        self.pick("A.md", ctrl)
        self.assertEqual(self.picked(), ["guides/setup.md", "A.md"])
        self.assertEqual(self.open_rel(), "guides/setup.md")
        # A refresh and a right click keep the selection
        window.load_docs()
        self.pick("A.md", button=Qt.MouseButton.RightButton)
        self.assertEqual(self.picked(), ["guides/setup.md", "A.md"])
        self.assertEqual(self.open_rel(), "guides/setup.md")
        # The menu is the one for several, and only on a selected row
        labels = []
        with patch("mdview.window.ContextMenu.exec",
                   lambda menu, _pos: labels.append([a.text() for a in menu.actions()])):
            for rel in ("A.md", "b.md"):
                window.show_explorer_menu(tree.visualItemRect(
                    window.explorer.item_for_tab(self.tab(rel))).center())
        self.assertIn("Copy file paths", labels[0])
        self.assertNotIn("Copy file paths", labels[1])
        self.assertFalse([text for menu in labels for text in menu if "archived" in text])
        # A folder is neither added nor opened
        self.pick("Zeta", ctrl)
        self.assertEqual(self.picked(), ["guides/setup.md", "A.md"])
        self.assertFalse(window.explorer.item_for_folder("Zeta").isExpanded())
        # Documents hidden by closing their folder don't count
        window.explorer.item_for_folder("guides").setExpanded(False)
        self.assertEqual(self.picked(), [])
        window.explorer.item_for_folder("guides").setExpanded(True)
        # A plain click goes back to one, and opens it
        self.pick("A.md")
        self.assertEqual((self.picked(), self.open_rel()), ([], "A.md"))
        # A range skips the folders in it, and can shrink again
        self.pick("guides/setup.md")
        self.pick("b.md", shift)
        self.assertEqual(self.picked(), ["guides/setup.md", "A.md", "b.md"])
        self.pick("A.md", shift)
        self.assertEqual(self.picked(), ["guides/setup.md", "A.md"])
        # The row left after a Ctrl+click is the one acted on
        self.pick("A.md", ctrl)
        self.assertIs(window.explorer_selection()[1], self.tab("guides/setup.md"))
        # Taking the last one out goes back to the open document
        self.pick("guides/setup.md", ctrl)
        self.assertEqual(len(tree.selectedItems()), 1)
        tree.selectAll()
        self.assertEqual(self.picked(),
                         ["guides/deep/notes.md", "guides/setup.md", "A.md", "b.md"])

    def test_a_drag_from_a_selected_row_carries_the_selection(self):
        window, tree = self.window, self.window.explorer.tree
        window.show()
        self.pick("A.md")
        self.pick("b.md", Qt.KeyboardModifier.ControlModifier)
        carried = []
        pos = tree.visualItemRect(window.explorer.item_for_tab(self.tab("b.md"))).center()
        with patch("mdview.explorer.QDrag.exec",
                   lambda *_: carried.extend(r.text(0) for r in tree._dragging_several)):
            QTest.mousePress(tree.viewport(), Qt.MouseButton.LeftButton, pos=pos)
            for step in (15, 30):
                move = QPointF(pos.x() + step, pos.y())
                self.app.sendEvent(tree.viewport(), QMouseEvent(
                    QEvent.Type.MouseMove, move, tree.viewport().mapToGlobal(move),
                    Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier))
        self.assertEqual(carried, ["A", "b"])
        self.assertEqual(self.open_rel(), "A.md")

    def test_actions_on_several(self):
        window = self.window
        tabs = [self.tab("A.md"), self.tab("guides/setup.md")]
        window.toggle_star(tabs[0])
        window.set_stars(tabs, True)
        self.assertEqual(self.starred(), ["A.md", "guides/setup.md"])
        window.set_stars(tabs, False)
        self.assertEqual(self.starred(), [])

        (self.folder / "x, y.md").write_text("x")
        window.load_docs()
        self.assertEqual(window.csv_paths([tabs[0], self.tab("x, y.md")]),
                         f'{self.folder / "A.md"},"{self.folder / "x, y.md"}"')

        with patch("mdview.window.ask_delete_several", return_value=False):
            window.delete_tabs(tabs)
        self.assertTrue((self.folder / "A.md").exists())
        with patch("mdview.window.ask_delete_several", return_value=True) as ask:
            window.delete_tabs(tabs)
        ask.assert_called_once()
        self.assertEqual(self.rels(), ["guides/deep/notes.md", "Zeta/z.md", "b.md", "x, y.md"])

        # One that can't be archived is reported, and the rest still are
        (self.folder / "archive" / "z.md").write_text("taken")
        with patch.object(window, "message") as message:
            window.archive_tabs([self.tab("Zeta/z.md"), self.tab("b.md")])
        message.assert_called_once()
        self.assertEqual(self.rels(), ["guides/deep/notes.md", "Zeta/z.md", "x, y.md"])
        self.assertTrue((self.folder / "archive" / "b.md").exists())

    def drop_several(self, rels, onto, below=False):
        """Drag these rows onto a folder, or to just above or below a document."""
        tree, explorer = self.window.explorer.tree, self.window.explorer
        explorer.select_tabs([self.tab(rel) for rel in rels])
        tree._dragging_several = tree.selected_documents()
        tree._dragging = tree._dragging_several[0]
        row = explorer.item_for_folder(onto)
        rect = tree.visualItemRect(row or explorer.item_for_tab(self.tab(onto)))
        pos = rect.center() if row else rect.bottomLeft() if below else rect.topLeft()
        event = QDropEvent(QPointF(pos), Qt.DropAction.MoveAction, QMimeData(),
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        try:
            tree.dropEvent(event)
        finally:
            tree._dragging, tree._dragging_several = None, []
        self.app.processEvents()

    def top(self):
        return [rel for rel in self.rels() if "/" not in rel]

    def test_dragging_several_onto_a_folder(self):
        self.window.show()
        self.window.explorer.item_for_folder("guides").setExpanded(True)
        self.drop_several(["A.md", "guides/setup.md", "b.md"], "guides")
        self.assertEqual([r for r in self.rels() if r.startswith("guides/")],
                         ["guides/deep/notes.md", "guides/setup.md", "guides/A.md", "guides/b.md"])
        self.assertTrue((self.folder / "guides" / "A.md").exists())
        self.assertEqual(self.picked(), ["guides/setup.md", "guides/A.md", "guides/b.md"])

    def test_dragging_several_between_documents(self):
        for name in ("c.md", "d.md"):
            (self.folder / name).write_text("x")
        self.window.load_docs()
        self.window.show()
        self.window.explorer.item_for_folder("guides").setExpanded(True)
        self.assertEqual(self.top(), ["A.md", "b.md", "c.md", "d.md"])
        # Next to one of their own, and one from another folder
        self.drop_several(["A.md", "c.md"], "c.md", below=True)
        self.assertEqual(self.top(), ["b.md", "A.md", "c.md", "d.md"])
        self.drop_several(["guides/setup.md", "d.md"], "b.md")
        self.assertEqual(self.top(), ["setup.md", "d.md", "b.md", "A.md", "c.md"])

    def test_moving_several_reports_names_taken(self):
        (self.folder / "guides" / "b.md").write_text("theirs")
        self.window.load_docs()
        with patch.object(self.window, "message") as message:
            self.window.move_documents([self.tab("A.md"), self.tab("b.md")], "guides")
        message.assert_called_once()
        self.assertEqual(self.top(), ["b.md"])
        self.assertEqual((self.folder / "guides" / "b.md").read_text(), "theirs")


if __name__ == "__main__":
    unittest.main()
