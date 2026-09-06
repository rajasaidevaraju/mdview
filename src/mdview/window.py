"""The main window: tabs, theming, file watching and edit mode."""

import os

import markdown
from PyQt6.QtCore import Qt, QSettings, QSize
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel,
                             QMainWindow, QMessageBox, QPushButton, QSizePolicy,
                             QTabBar, QTabWidget, QToolBar, QToolButton,
                             QVBoxLayout, QWidget)

from .dialogs import CANCEL, SAVE, ask_save_changes
from .document_tab import DocumentTab
from .icons import svg_icon
from .render import shade_table_rows
from .search import SearchBar
from .styles import app_stylesheet, ghost_button_style, markdown_css
from .theme import effective_dark_mode, theme_colors
from .watcher import DocsWatcher

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class MarkdownViewer(QMainWindow):
    def __init__(self, docs_path):
        super().__init__()
        self.docs_path = docs_path

        # Shared markdown converter, reset between files
        self.md = markdown.Markdown(extensions=[
            'fenced_code',
            'codehilite',
            'tables',
            'toc',
            'extra',
            'nl2br'
        ])
        self._html_style = None

        # Persistence
        self.settings = QSettings("Niruthi", "MdView")
        
        # Theme management
        self.theme_mode = self.settings.value("theme_mode", "System")
        self.is_dark = effective_dark_mode(self.theme_mode)
        self.apply_theme_colors()
        
        self.icon_path = os.path.join(PROJECT_ROOT, "logo.svg")
        self.setWindowTitle("Markdown Viewer")
        self.setWindowIcon(QIcon(self.icon_path))
        self.resize(1100, 800)

        # Main Layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.layout = QVBoxLayout(central_widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)

        # Toolbar
        self.toolbar = QToolBar("Main Toolbar")
        self.toolbar.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolbar)

        self.refresh_btn = QPushButton(" Refresh")
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(self.load_docs)
        self.toolbar.addWidget(self.refresh_btn)

        # Spacer
        spacer1 = QWidget()
        spacer1.setFixedWidth(10)
        self.toolbar.addWidget(spacer1)

        # Edit / Save actions for the built-in editor
        self.new_btn = QPushButton(" New")
        self.new_btn.setToolTip("New document (Ctrl+N)")
        self.new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_btn.clicked.connect(self.new_document)
        self.toolbar.addWidget(self.new_btn)

        self.edit_btn = QPushButton(" Edit")
        self.edit_btn.setToolTip("Edit this file (Ctrl+E)")
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.clicked.connect(self.toggle_edit_mode)
        self.toolbar.addWidget(self.edit_btn)

        self.save_btn = QPushButton(" Save")
        self.save_btn.setToolTip("Save changes (Ctrl+S)")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_current_file)
        self.save_action = self.toolbar.addWidget(self.save_btn)
        self.save_action.setVisible(False)

        # Search Bar (Ctrl+F)
        self.search_bar = SearchBar(self.current_view)
        self.layout.addWidget(self.search_bar)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(False)
        self.tabs.setTabsClosable(False)
        self.tabs.setMovable(True)
        self.tabs.tabBar().tabMoved.connect(self.save_tab_order)
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.tabs.tabBar().setCursor(Qt.CursorShape.PointingHandCursor)
        self.layout.addWidget(self.tabs)

        # File watcher for auto-refresh
        self.watcher = DocsWatcher(self)
        self.watcher.changed.connect(self.handle_fs_change)

        # Shortcuts
        QShortcut(QKeySequence.StandardKey.Find, self, self.search_bar.show_bar)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.search_bar.hide_bar)
        QShortcut(QKeySequence(Qt.Key.Key_F3), self, self.search_bar.find_next)
        QShortcut(QKeySequence("Shift+F3"), self, self.search_bar.find_prev)
        QShortcut(QKeySequence.StandardKey.Save, self, self.save_current_file)
        QShortcut(QKeySequence("Ctrl+E"), self, self.toggle_edit_mode)
        QShortcut(QKeySequence.StandardKey.New, self, self.new_document)
        QShortcut(QKeySequence.StandardKey.Close, self, self.close_current_tab)
        
        # Theme Selector pinned to the right edge of the toolbar
        spacer2 = QWidget()
        spacer2.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.toolbar.addWidget(spacer2)
        
        self.theme_combo = QComboBox()
        self.theme_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_combo.addItems(["System", "Light", "Dark"])
        self.theme_combo.setCurrentText(self.theme_mode)
        self.theme_combo.currentTextChanged.connect(self.change_theme)
        
        # Add a custom arrow indicator with dynamic color
        self.theme_layout = QHBoxLayout(self.theme_combo)
        self.theme_layout.setContentsMargins(0, 0, 10, 0)
        self.theme_layout.addStretch()
        self.arrow_label = QLabel("▼")
        self.arrow_label.setStyleSheet(f"color: {self.colors['text_main']}; font-size: 8px; border: none; background: transparent;")
        self.arrow_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.theme_layout.addWidget(self.arrow_label)
        
        self.toolbar.addWidget(self.theme_combo)
        
        self.style_toolbar_buttons()
        self.apply_qss()
        self.load_docs()

    def toolbar_button_colors(self):
        """One accent per action, kept legible against either background."""
        return {
            self.refresh_btn: ("refresh", self.colors['accent']),
            self.new_btn: ("plus", self.is_dark and '#b392f0' or '#6f42c1'),
            self.edit_btn: ("edit", self.is_dark and '#e8a33d' or '#c9700d'),
            self.save_btn: ("save", self.is_dark and '#4ec98a' or '#1e8449'),
        }

    def style_toolbar_buttons(self):
        for button, (icon_name, color) in self.toolbar_button_colors().items():
            button.setIcon(svg_icon(icon_name, color))
            button.setStyleSheet(ghost_button_style(
                color, self.colors['btn_bg'], self.colors['btn_hover']))

    def apply_theme_colors(self):
        self.colors = theme_colors(self.is_dark)

    def apply_qss(self):
        self.setStyleSheet(app_stylesheet(self.colors, self.is_dark))
    def change_theme(self, mode):
        self.theme_mode = mode
        self.settings.setValue("theme_mode", mode)
        self.is_dark = effective_dark_mode(self.theme_mode)
        self.apply_theme_colors()
        self.apply_qss()
        self.style_toolbar_buttons()
        # Update arrow color
        self.arrow_label.setStyleSheet(f"color: {self.colors['text_main']}; font-size: 8px; border: none; background: transparent;")
        # Invalidate cached CSS and mark tabs for lazy re-render
        self._html_style = None
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            if isinstance(widget, DocumentTab):
                widget.rendered = False
                widget.highlighter.set_theme(self.is_dark)
                self.style_tab(widget)
                if widget.file_path is None:
                    # Recolour the close cross for the new palette
                    self.add_close_button(widget)
        self.render_tab(self.tabs.currentIndex(), preserve_scroll=True)

    def save_tab_order(self):
        order = []
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            if isinstance(widget, DocumentTab) and widget.file_path:
                order.append(os.path.basename(widget.file_path))
            else:
                order.append(self.tabs.tabText(i))
        self.settings.setValue("tab_order", order)

    def save_last_tab(self, index):
        if index >= 0:
            self.settings.setValue("last_tab", self.tab_title(index))

    def tab_title(self, index):
        # The tab label carries a dirty marker, so ask the tab for its name
        widget = self.tabs.widget(index)
        if isinstance(widget, DocumentTab):
            return widget.title
        return self.tabs.tabText(index)

    def on_tab_changed(self, index):
        self.save_last_tab(index)
        self.render_tab(index)
        self.update_edit_ui()

    # --- Search ---

    # --- Search ---

    def current_view(self):
        tab = self.current_tab()
        return tab.current_view() if tab is not None else None


    # --- Auto-refresh ---

    def handle_fs_change(self, dirty_files, dir_dirty):
        if dir_dirty:
            try:
                current = {os.path.join(self.docs_path, f)
                           for f in os.listdir(self.docs_path) if f.endswith(".md")}
            except OSError:
                current = set()
            open_files = {tab.file_path for tab in self.document_tabs()
                          if tab.file_path is not None}
            if current != open_files:
                self.load_docs()
                return

        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            if not isinstance(browser, DocumentTab) or browser.file_path is None:
                continue
            changed = browser.file_path in dirty_files
            if not changed and dir_dirty and browser.rendered:
                # Editors that save by replacing the file only reliably
                # trigger directoryChanged, so fall back to mtime
                try:
                    changed = os.path.getmtime(browser.file_path) != browser.mtime
                except OSError:
                    changed = False
            if changed:
                # Re-add the path: the watcher drops files that were replaced
                if os.path.exists(browser.file_path):
                    self.watcher.rearm(browser.file_path)
                browser.rendered = False
                if i == self.tabs.currentIndex():
                    self.render_tab(i, preserve_scroll=True)

    def load_docs(self):
        # A rebuild drops every file-backed widget, so settle their edits first.
        # Documents that were never saved have no file to reload from, so they
        # survive the rebuild instead of being written out.
        unsaved = [tab for tab in self.document_tabs() if tab.file_path is None]
        if not self.confirm_discarding_edits(
                [tab for tab in self.document_tabs() if tab.file_path is not None]):
            return

        # Remember current session's tab if this is a refresh
        current_idx = self.tabs.currentIndex()
        current_title = self.tab_title(current_idx) if current_idx >= 0 else None
        
        # Block signals so we don't overwrite the 'last_tab' setting while rebuilding
        self.tabs.blockSignals(True)
        self.tabs.clear()

        # Watch the folder itself even when there is nothing to open, so tabs
        # appear as soon as files show up
        self.watcher.watch(self.docs_path if os.path.exists(self.docs_path) else None, [])

        if not os.path.exists(self.docs_path):
            label = QLabel(f"Docs folder not found: {self.docs_path}")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet(f"color: {self.colors['text_main']}; font-size: 15px;")
            self.tabs.addTab(label, "Error")
            self.restore_unsaved_tabs(unsaved)
            self.tabs.blockSignals(False)
            return

        files = sorted([f for f in os.listdir(self.docs_path) if f.endswith(".md")])
        
        # Sort based on saved order
        saved_order = self.settings.value("tab_order", [])
        if saved_order:
            def sort_key(f):
                display_title = f[:-3] if f.lower().endswith(".md") else f
                if f in saved_order:
                    return saved_order.index(f)
                if display_title in saved_order:
                    return saved_order.index(display_title)
                return 999
            files.sort(key=sort_key)

        if not files:
            label = QLabel("No .md files found in docs folder.")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet(f"color: {self.colors['text_main']}; font-size: 15px;")
            self.tabs.addTab(label, "Info")
            self.restore_unsaved_tabs(unsaved)
            self.tabs.blockSignals(False)
            return

        paths = []
        for filename in files:
            file_path = os.path.join(self.docs_path, filename)
            # Remove .md extension for display
            display_title = filename[:-3] if filename.lower().endswith(".md") else filename
            self.add_tab(display_title, file_path)
            paths.append(file_path)

        self.restore_unsaved_tabs(unsaved)

        # Re-arm the file watcher on what is now open
        self.watcher.watch(self.docs_path, paths)

        # Determine which tab to select
        # Priority: 1. Current session title (refresh) > 2. Settings last_tab (restart)
        target_tab = current_title or self.settings.value("last_tab")
        
        if target_tab:
            for i in range(self.tabs.count()):
                if self.tab_title(i) == target_tab:
                    self.tabs.setCurrentIndex(i)
                    break

        self.tabs.blockSignals(False)
        # Signals were blocked during the rebuild, so render the visible tab now
        self.render_tab(self.tabs.currentIndex())
        self.update_edit_ui()

    # --- Editing ---

    def document_tabs(self):
        return [tab for tab in (self.tabs.widget(i) for i in range(self.tabs.count()))
                if isinstance(tab, DocumentTab)]

    def restore_unsaved_tabs(self, tabs):
        """Put never-saved documents back after the tab list was rebuilt."""
        for tab in tabs:
            index = self.tabs.addTab(tab, tab.title + (" •" if tab.is_dirty() else ""))
            self.add_close_button(tab)
            self.tabs.setCurrentIndex(index)

    def add_close_button(self, tab):
        """Give a never-saved document a cross to dismiss it.

        Only these tabs get one: tabs backed by a file in the docs folder are a
        view of that folder, so closing them would just undo itself on refresh.
        """
        button = QToolButton()
        button.setIcon(svg_icon("cancel", self.colors['text_main'], 14))
        # Size it explicitly: left to itself the button asks for more room than
        # the tab gives it and gets clipped
        button.setIconSize(QSize(14, 14))
        button.setFixedSize(QSize(18, 18))
        button.setAutoRaise(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip("Close this document (Ctrl+W)")
        button.setStyleSheet(f"""
            QToolButton {{
                border: none;
                border-radius: 9px;
                padding: 0px;
                background: transparent;
            }}
            QToolButton:hover {{
                background-color: {self.colors['bg_tab']};
            }}
        """)
        button.clicked.connect(lambda _, t=tab: self.close_tab(t))
        self.tabs.tabBar().setTabButton(self.tabs.indexOf(tab),
                                        QTabBar.ButtonPosition.RightSide, button)

    def close_current_tab(self):
        tab = self.current_tab()
        if tab is not None and tab.file_path is None:
            self.close_tab(tab)

    def close_tab(self, tab):
        """Drop a never-saved document. False means the user backed out."""
        index = self.tabs.indexOf(tab)
        if index < 0:
            return False

        if tab.is_dirty():
            self.tabs.setCurrentIndex(index)
            choice = self.ask_to_save(tab)
            if choice == CANCEL:
                # Back to editing, nothing lost
                if not tab.editing:
                    tab.set_editing(True)
                    tab.editor.setFocus()
                    self.update_edit_ui()
                return False
            if choice == SAVE and not self.save_tab(tab):
                return False
            if choice == SAVE:
                # It has a home now, so it stays open like any other document
                return True

        self.tabs.removeTab(self.tabs.indexOf(tab))
        tab.deleteLater()
        self.update_edit_ui()
        return True

    def new_document(self):
        """Open an empty, unsaved document; Save asks where to put it."""
        title = self.unique_untitled()
        index = self.add_tab(title, None)
        tab = self.tabs.widget(index)
        self.add_close_button(tab)
        self.tabs.setCurrentIndex(index)
        tab.set_editing(True)
        tab.editor.setFocus()
        self.update_edit_ui()

    def unique_untitled(self):
        taken = {tab.title for tab in self.document_tabs()}
        title = "untitled"
        counter = 2
        while title in taken:
            title = f"untitled-{counter}"
            counter += 1
        return title

    def choose_file_path(self, tab):
        """Ask where a never-saved document should live. False means cancelled."""
        suggested = os.path.join(self.docs_path, f"{tab.title}.md")
        path, _ = QFileDialog.getSaveFileName(
            self, "Save document", suggested, "Markdown (*.md);;All files (*)")
        if not path:
            return False
        if not os.path.splitext(path)[1]:
            path += ".md"

        tab.file_path = path
        tab.browser.file_path = path
        name = os.path.basename(path)
        tab.title = name[:-3] if name.lower().endswith(".md") else name
        index = self.tabs.indexOf(tab)
        self.tabs.setTabText(index, tab.title)
        self.tabs.tabBar().setTabButton(index, QTabBar.ButtonPosition.RightSide, None)
        return True

    def current_tab(self):
        tab = self.tabs.currentWidget()
        return tab if isinstance(tab, DocumentTab) else None

    def toggle_edit_mode(self):
        tab = self.current_tab()
        if tab is None:
            QMessageBox.warning(self, "Error", "No file associated with this tab.")
            return

        if tab.editing:
            if not self.leave_edit_mode(tab):
                return
        else:
            if not tab.is_dirty():
                # Pick up anything written to the file since the last render
                self.reload_editor(tab)
            tab.set_editing(True)
            tab.editor.setFocus()

        self.update_edit_ui()

    def leave_edit_mode(self, tab):
        """Switch a tab back to the rendered view. False means the user cancelled."""
        if tab.is_dirty():
            choice = self.ask_to_save(tab)
            if choice == CANCEL:
                return False
            if choice == SAVE:
                if not self.save_tab(tab):
                    return False
            else:
                self.reload_editor(tab)
                tab.rendered = False
        tab.set_editing(False)
        self.render_tab(self.tabs.indexOf(tab))
        tab.browser.setFocus()
        return True

    def ask_to_save(self, tab):
        return ask_save_changes(self, tab.title, self.colors, self.is_dark)

    def reload_editor(self, tab):
        if tab.file_path is None:
            # Nothing on disk to go back to: an empty document is the baseline
            tab.set_editor_text("")
            self.on_dirty_changed(tab)
            return
        try:
            with open(tab.file_path, "r", encoding="utf-8") as f:
                tab.set_editor_text(f.read())
            self.on_dirty_changed(tab)
        except OSError as e:
            QMessageBox.critical(self, "Error", f"Could not read file: {e}")

    def save_current_file(self):
        tab = self.current_tab()
        if tab is not None and tab.editing:
            self.save_tab(tab)

    def save_tab(self, tab):
        if tab.file_path is None and not self.choose_file_path(tab):
            return False
        try:
            with open(tab.file_path, "w", encoding="utf-8") as f:
                f.write(tab.editor.toPlainText())
        except OSError as e:
            QMessageBox.critical(self, "Error", f"Could not save file: {e}")
            return False

        tab.mark_clean()
        self.watcher.rearm(tab.file_path)
        self.on_dirty_changed(tab)
        # The watcher will fire for our own write, so re-render right away
        tab.rendered = False
        self.render_tab(self.tabs.indexOf(tab))
        self.update_edit_ui()
        return True

    def on_dirty_changed(self, tab):
        dirty = tab.is_dirty()
        index = self.tabs.indexOf(tab)
        if index >= 0:
            self.tabs.setTabText(index, tab.title + (" •" if dirty else ""))
        if tab is self.current_tab():
            self.update_edit_ui()

    def update_edit_ui(self):
        tab = self.current_tab()
        editing = tab is not None and tab.editing
        self.edit_btn.setEnabled(tab is not None)
        self.edit_btn.setText(" View" if editing else " Edit")
        self.edit_btn.setIcon(svg_icon("view" if editing else "edit",
                                       self.toolbar_button_colors()[self.edit_btn][1]))
        self.edit_btn.setToolTip("Back to the rendered view (Ctrl+E)" if editing
                                 else "Edit this file (Ctrl+E)")
        # Only offer Save when there is something to save
        self.save_action.setVisible(editing and tab.is_dirty())

    def confirm_discarding_edits(self, tabs=None):
        """Save or discard every dirty tab. False means the user cancelled."""
        for tab in (self.document_tabs() if tabs is None else tabs):
            if not tab.is_dirty():
                continue
            self.tabs.setCurrentIndex(self.tabs.indexOf(tab))
            choice = self.ask_to_save(tab)
            if choice == CANCEL:
                return False
            if choice == SAVE and not self.save_tab(tab):
                return False
            tab.mark_clean()
            self.on_dirty_changed(tab)
        return True

    def closeEvent(self, event):
        if self.confirm_discarding_edits():
            event.accept()
        else:
            event.ignore()
    def add_tab(self, title, file_path):
        # Create the tab without rendering; content is converted lazily
        # the first time the tab is shown (see render_tab)
        tab = DocumentTab(file_path, title, self.is_dark)
        self.style_tab(tab)
        tab.editor.textChanged.connect(lambda t=tab: self.on_dirty_changed(t))
        return self.tabs.addTab(tab, title)

    def style_tab(self, tab):
        tab.browser.code_hover_color = self.colors['accent']
        tab.browser.setStyleSheet(
            f"background-color: {self.colors['html_bg']}; border: none;")
        tab.editor.setStyleSheet(f"""
            QPlainTextEdit {{
                background-color: {self.colors['html_bg']};
                color: {self.colors['html_text']};
                border: none;
                selection-background-color: {self.colors['accent']};
                selection-color: white;
            }}
        """)

    def render_tab(self, index, preserve_scroll=False):
        tab = self.tabs.widget(index)
        if not isinstance(tab, DocumentTab) or tab.rendered:
            return
        browser = tab.browser

        if tab.file_path is None:
            # Never saved: the buffer is the only copy there is
            md_content = tab.editor.toPlainText()
        else:
            try:
                tab.mtime = os.path.getmtime(tab.file_path)
                with open(tab.file_path, "r", encoding="utf-8") as f:
                    md_content = f.read()
            except Exception as e:
                md_content = f"# Error\nCould not read file: {e}"

        try:
            self.md.reset()
            html_content = shade_table_rows(self.md.convert(md_content),
                                            self.colors['table_row_even'])
        except Exception as e:
            html_content = f"<h1>Error rendering markdown</h1><p>{e}</p><pre>{md_content}</pre>"

        scroll_pos = browser.verticalScrollBar().value() if preserve_scroll else 0
        self.style_tab(tab)
        browser.setHtml(self.get_html_style() + html_content)
        if preserve_scroll:
            browser.verticalScrollBar().setValue(scroll_pos)
        # Never clobber edits in progress with what is on disk
        if not tab.editing and not tab.is_dirty():
            tab.set_editor_text(md_content)
            self.on_dirty_changed(tab)
        tab.rendered = True

    def get_html_style(self):
        if self._html_style is None:
            self._html_style = markdown_css(self.colors, self.is_dark)
        return self._html_style

