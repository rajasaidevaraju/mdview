"""The explorer: subfolders as groups of documents. Run with PYTHONPATH=src."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

from mdview.explorer import DOCUMENT, FOLDER, KIND, PAYLOAD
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
        self.addCleanup(window.deleteLater)
        return window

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


if __name__ == "__main__":
    unittest.main()
