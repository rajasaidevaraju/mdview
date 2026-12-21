"""The main window: tabs, theming, file watching and edit mode."""

import os

from PyQt6 import sip
from PyQt6.QtCore import (QEasingCurve, QEvent, QFile, QObject, QPropertyAnimation, Qt,
                          QSettings, QSize, QTimer)
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QApplication, QFileDialog, QGraphicsOpacityEffect,
                             QLabel,
                             QMainWindow, QPushButton, QSizePolicy,
                             QSplitter, QStackedWidget, QTabBar, QTabWidget,
                             QToolBar,
                             QToolButton, QVBoxLayout, QWidget)

from .archive import ArchiveError, ArchiveStore
from .archive_panel import ArchiveDrawer, ArchiveStrip
from .browser import zoom_key
from .context_menu import ContextMenu, restyle_text_field_menus
from .dialogs import (CANCEL, DISCARD, ERROR, INFO, SAVE, ask_archive, ask_save_conflict,
                      ask_convert_to_utf8, ask_delete, ask_rename, ask_save_changes, ask_save_name,
                      show_message)
from .document_tab import DocumentTab
from .icons import svg_icon
from .paths import PROJECT_ROOT
from .render import convert_markdown, opening_passage, warm_up
from .scroll_sync import (editor_anchor, scroll_editor_to_line,
                          scroll_view_to_line, view_top_line)
from .search import SearchBar
from .shortcuts import (ARCHIVE_SHORTCUT, COPY_FOLDER_SHORTCUT, DRAWER_SHORTCUT,
                        RENAME_SHORTCUT, SHORTCUTS_SHORTCUT, register_shortcuts,
                        show_shortcuts)
from .styles import (app_stylesheet,
                     markdown_css, tooltip_stylesheet)
from .tab_strip import ScrollingTabBar, TabOverflowControls
from .terminal import open_terminal
from .textfiles import (DocumentChangedError, NotUtf8Error, convert_to_utf8, disk_version,
                        read_text, read_versioned_text, write_atomic)
from .theme import effective_dark_mode, theme_colors
from .theme_picker import ThemePicker
from .toast import show_toast
from .watcher import DocsWatcher
from .welcome import LoadingPage, WelcomePage



def display_title(filename):
    """A file's tab label: its name without the .md extension."""
    return filename[:-3] if filename.lower().endswith(".md") else filename


class AfterFirstPaint(QObject):
    """Calls `callback` once `widget` has been painted for the first time.

    A zero-delay timer alone can fire before the window's first paint and
    hold it back; one started from inside the paint runs after it."""

    def __init__(self, widget, callback):
        super().__init__(widget)
        self.callback = callback
        widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Paint:
            watched.removeEventFilter(self)
            QTimer.singleShot(0, self.callback)
            self.deleteLater()
        return False


class MarkdownViewer(QMainWindow):
    def __init__(self, docs_path=None, missing=None, load_after_paint=False,
                 single_file=None):
        """Open `docs_path`, or with None, a welcome page that asks for a
        folder. `missing` is a remembered folder that has since gone.

        With `single_file`, open just that document: no tab bar, archive or
        folder actions, and nothing about the docs folder is remembered.

        With `load_after_paint`, the documents are loaded once the window is
        on screen, so it appears without waiting for the first render."""
        super().__init__()
        restyle_text_field_menus()
        self.single_file = os.path.abspath(single_file) if single_file else None
        if self.single_file:
            docs_path = os.path.dirname(self.single_file)
            missing = None
        self.docs_path = docs_path
        # The terminal opens in the docs folder
        self.project_path = docs_path
        # A lone file's folder is not a docs folder: its archive is not ours
        self.archive_store = ArchiveStore(None if self.single_file else docs_path)

        # Once the event loop runs, i.e. after the window is shown, so the
        # welcome page doesn't wait for Markdown to load
        QTimer.singleShot(0, warm_up)
        self._html_style = None
        self._theme_cover = None
        # (browser, callback) waiting on a preview to start the theme fade
        self._theme_wait = None
        # File path -> mtime at which the user was last told it isn't UTF-8,
        # so a re-render (theme change, refresh) doesn't ask all over again
        self._encoding_prompted = {}
        self._arranging = False

        self.settings = QSettings("Niruthi", "MdView")
        
        self.theme_mode = self.settings.value("theme_mode", "System")
        self.is_dark = effective_dark_mode(self.theme_mode)
        self.apply_theme_colors()
        
        self.icon_path = os.path.join(PROJECT_ROOT, "logo.svg")
        self.update_window_title()
        self.setWindowIcon(QIcon(self.icon_path))
        self.resize(1100, 800)

        # The documents, or the welcome page until a folder is chosen
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        central_widget = QWidget()
        self.pages.addWidget(central_widget)
        self.welcome = WelcomePage(missing)
        self.welcome.choose.connect(self.choose_folder)
        self.pages.addWidget(self.welcome)
        self.layout = QVBoxLayout(central_widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)

        self.toolbar = QToolBar("Main Toolbar")
        self.toolbar.setObjectName("mainToolbar")
        self.toolbar.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolbar)

        self.new_btn = QPushButton(" New")
        self.new_btn.setObjectName("newDocument")
        self.new_btn.setToolTip("New document (Ctrl+N)")
        self.new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_btn.clicked.connect(self.new_document)
        self.new_action = self.toolbar.addWidget(self.new_btn)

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

        self.archive_btn = QPushButton(" Archive")
        self.archive_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.archive_btn.clicked.connect(lambda: self.archive_current(confirm=True))
        self.archive_action = self.toolbar.addWidget(self.archive_btn)

        self.archive_separator = self.toolbar.addSeparator()

        self.refresh_btn = QPushButton(" Refresh")
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        # An explicit refresh re-reads everything, images in media/ included
        self.refresh_btn.clicked.connect(lambda: self.load_docs(rerender=True))
        self.toolbar.addWidget(self.refresh_btn)

        self.terminal_btn = QPushButton(" Terminal")
        self.terminal_btn.setToolTip(f"Open a terminal in {self.project_path}")
        self.terminal_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.terminal_btn.clicked.connect(self.open_project_terminal)
        self.toolbar.addWidget(self.terminal_btn)

        self.folder_btn = QPushButton(" Folder")
        self.folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.folder_btn.clicked.connect(self.choose_folder)
        self.folder_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.folder_btn.customContextMenuRequested.connect(self.show_folder_menu)
        self.folder_action = self.toolbar.addWidget(self.folder_btn)

        self.search_bar = SearchBar(self.current_view)
        self.search_bar.apply_colors(self.colors, self.is_dark)
        self.layout.addWidget(self.search_bar)

        self.tabs = QTabWidget()
        # Must be in place before any tab is added
        self.tabs.setTabBar(ScrollingTabBar())
        self.tab_overflow = TabOverflowControls(self.tabs, self.tabs.tabBar())
        self.tabs.setCornerWidget(self.tab_overflow, Qt.Corner.TopRightCorner)
        self.tab_overflow.apply_colors(self.colors)
        self.tabs.setDocumentMode(False)
        self.tabs.setTabsClosable(False)
        self.tabs.setMovable(True)
        self.tabs.tabBar().tabMoved.connect(self.save_tab_order)
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.tabs.tabBar().setCursor(Qt.CursorShape.PointingHandCursor)
        self.tabs.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.tabBar().customContextMenuRequested.connect(self.show_tab_menu)
        self.tabs.tabBar().tooltip_provider = self.tab_hover_text

        # The drawer is a peer of the tabs rather than an overlay, so reading an
        # archived document never hides the document you were already reading
        self.body = QSplitter(Qt.Orientation.Vertical)
        self.body.setChildrenCollapsible(False)
        self.body.addWidget(self.tabs)
        self.archive_drawer = ArchiveDrawer(self.archive_store, self.render_markdown, settings=self.settings)
        self.archive_drawer.unarchived.connect(self.on_unarchived)
        self.archive_drawer.delete_requested.connect(self.delete_archived)
        self.archive_drawer.closed.connect(self.hide_archive)
        self.archive_drawer.hide()
        self.body.addWidget(self.archive_drawer)
        self.body.setStretchFactor(0, 3)
        self.body.setStretchFactor(1, 2)
        self.layout.addWidget(self.body, 1)

        self.archive_strip = ArchiveStrip()
        self.archive_strip.clicked.connect(self.toggle_archive)
        self.layout.addWidget(self.archive_strip)

        self.watcher = DocsWatcher(self)
        self.watcher.changed.connect(self.handle_fs_change)

        self.document_shortcuts = register_shortcuts(self)
        
        # Theme Selector pinned to the right edge of the toolbar
        spacer2 = QWidget()
        spacer2.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.toolbar.addWidget(spacer2)

        # Icon only: it sits with the theme picker, away from the document actions
        self.shortcuts_btn = QPushButton()
        self.shortcuts_btn.setToolTip(f"Keyboard shortcuts ({SHORTCUTS_SHORTCUT})")
        self.shortcuts_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.shortcuts_btn.clicked.connect(self.show_shortcuts)
        self.toolbar.addWidget(self.shortcuts_btn)
        gap = QWidget()
        gap.setFixedWidth(6)
        self.toolbar.addWidget(gap)
        
        self.theme_combo = ThemePicker(self.theme_mode)
        self.theme_combo.currentTextChanged.connect(self.change_theme)
        self.toolbar.addWidget(self.theme_combo)

        if self.single_file:
            self.enter_single_file_mode()

        self.style_theme_combo()
        self.style_toolbar_buttons()
        self.apply_qss()
        self.apply_archive_colors()
        self.welcome.apply_colors(self.colors, self.is_dark)
        self.show_folder_state()
        # Shown in the first frame, until the documents have loaded
        self.loading = None
        if self.docs_path:
            if load_after_paint:
                self.loading = LoadingPage(self.icon_path, self.docs_path)
                self.loading.apply_colors(self.colors, self.is_dark)
                self.pages.addWidget(self.loading)
                self.pages.setCurrentWidget(self.loading)
                AfterFirstPaint(self.loading, self.finish_loading_page)
            else:
                self.load_docs()

    # --- Docs folder ---

    def finish_loading_page(self):
        """Load the documents behind the loading page, then swap it out."""
        self.load_docs()
        self.show_folder_state()
        self.pages.removeWidget(self.loading)
        self.loading.deleteLater()
        self.loading = None

    def enter_single_file_mode(self):
        """One document on its own: hide everything that is about a folder."""
        self.tabs.tabBar().hide()
        self.tab_overflow.hide()
        self.archive_strip.hide()
        for action in (self.new_action, self.archive_action,
                       self.archive_separator, self.folder_action):
            action.setVisible(False)
        self.refresh_btn.setToolTip("Reload the document from disk")

    def update_window_title(self, dirty=False):
        if self.single_file:
            name = os.path.basename(self.single_file)
            self.setWindowTitle(f"{'• ' if dirty else ''}{name} — Markdown Viewer")
        else:
            self.setWindowTitle("Markdown Viewer")

    def show_folder_state(self):
        """The welcome page with document actions off, or the documents."""
        has_folder = bool(self.docs_path)
        self.pages.setCurrentIndex(0 if has_folder else 1)
        for widget in (self.refresh_btn, self.new_btn, self.edit_btn,
                       self.archive_btn, self.terminal_btn):
            widget.setEnabled(has_folder)
        for shortcut in self.document_shortcuts:
            shortcut.setEnabled(has_folder)
        self.folder_btn.setToolTip(
            f"Docs folder: {self.docs_path}\nClick to open another folder, "
            f"right-click to copy its path ({COPY_FOLDER_SHORTCUT})"
            if has_folder else "Choose the folder with your markdown documents")
        self.terminal_btn.setToolTip(f"Open a terminal in {self.project_path}"
                                     if has_folder else "")

    def show_folder_menu(self, position):
        menu = ContextMenu(self)
        muted = self.is_dark and '#9aa5b1' or '#5d6d7e'
        copy = menu.addAction(f"Copy folder path\t{COPY_FOLDER_SHORTCUT}")
        copy.setIcon(svg_icon("copy", muted, 15))
        copy.setEnabled(bool(self.docs_path))
        copy.triggered.connect(self.copy_folder_path)
        other = menu.addAction("Open another folder…")
        other.setIcon(svg_icon("folder", muted, 15))
        other.triggered.connect(self.choose_folder)
        menu.exec(self.folder_btn.mapToGlobal(position))

    def copy_folder_path(self):
        if not self.docs_path:
            return
        QApplication.clipboard().setText(self.docs_path)
        # Under the Folder button, or the Terminal one when a single file
        # hides it: both are about the folder
        button = self.folder_btn if self.folder_btn.isVisible() else self.terminal_btn
        anchor = button.mapTo(self, button.rect().bottomLeft())
        show_toast(self, "Folder path copied", anchor, below=True)

    def choose_folder(self):
        """Ask for a docs folder, remember it, and open it."""
        if self.single_file:
            return
        start = self.docs_path or self.settings.value("docs_path") \
            or os.path.expanduser("~/Documents")
        while start and not os.path.isdir(start):
            start = os.path.dirname(start)
        with self.watcher.held():
            chosen = QFileDialog.getExistingDirectory(
                self, "Choose the folder with your markdown documents", start)
        if not chosen:
            return
        chosen = os.path.abspath(chosen)
        self.open_folder(chosen)

    def open_folder(self, path):
        """Swap the tab bar over to another docs folder."""
        if path == self.docs_path:
            self.settings.setValue("docs_path", path)
            return
        # Every tab is about to go, so settle their edits first
        if not self.confirm_discarding_edits():
            return
        self.tabs.blockSignals(True)
        try:
            while self.tabs.count():
                widget = self.tabs.widget(0)
                self.tabs.removeTab(0)
                widget.deleteLater()
        finally:
            self.tabs.blockSignals(False)
        self.docs_path = path
        self.project_path = path
        self._encoding_prompted = {}
        self.archive_store.set_folder(path)
        if self.archive_drawer.isVisible():
            self.hide_archive()
        self.show_folder_state()
        self.load_docs()
        self.settings.setValue("docs_path", path)

    def show_shortcuts(self):
        show_shortcuts(self, self.colors, self.is_dark)

    def open_project_terminal(self):
        """A shell at the project root, for the commands these docs describe."""
        if open_terminal(self.project_path) is None:
            self.message(
                "No terminal found",
                "Could not find a terminal emulator to open.\n\n"
                f"Project: {self.project_path}")

    def message(self, heading, text, kind="warning"):
        show_message(self, heading, text, self.colors, self.is_dark, kind)

    def toolbar_button_colors(self):
        foreground = self.colors['text_main']
        tab = self.current_tab()
        return {
            self.new_btn: ("plus", "#ffffff"),
            self.edit_btn: ("view" if tab and tab.editing else "edit", foreground),
            self.save_btn: ("save", '#4ec98a' if self.is_dark else '#1a7f37'),
            self.archive_btn: ("archive", foreground),
            self.refresh_btn: ("refresh", foreground),
            self.terminal_btn: ("terminal", foreground),
            self.folder_btn: ("folder", foreground),
            self.shortcuts_btn: ("keyboard", self.colors['text_muted']),
        }

    def style_toolbar_buttons(self):
        for button, (icon_name, color) in self.toolbar_button_colors().items():
            button.setProperty("toolbarCommand", True)
            # Tab still reaches them, but a mouse click doesn't leave the
            # focus ring behind on the button
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            button.setIcon(svg_icon(icon_name, color))

    def style_theme_combo(self):
        self.theme_combo.apply_colors(self.colors, self.is_dark)

    def apply_theme_colors(self):
        self.colors = theme_colors(self.is_dark)

    def apply_qss(self):
        self.setStyleSheet(app_stylesheet(self.colors, self.is_dark))
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(tooltip_stylesheet(self.colors, self.is_dark))

    def change_theme(self, mode):
        # Freeze the old look on top while everything restyles underneath,
        # then crossfade once the preview has re-rendered in the new colours
        cover = self._cover_for_theme_change()
        self.theme_mode = mode
        self.settings.setValue("theme_mode", mode)
        self.is_dark = effective_dark_mode(self.theme_mode)
        self.apply_theme_colors()
        self.apply_qss()
        self.style_toolbar_buttons()
        self.style_theme_combo()
        self.search_bar.apply_colors(self.colors, self.is_dark)
        self.tab_overflow.apply_colors(self.colors)
        # Invalidate cached CSS and mark tabs for lazy re-render
        self._html_style = None
        self.apply_archive_colors()
        self.welcome.apply_colors(self.colors, self.is_dark)
        if self.loading is not None:
            self.loading.apply_colors(self.colors, self.is_dark)
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            if isinstance(widget, DocumentTab):
                widget.rendered = False
                widget.apply_theme(self.colors, self.is_dark)
                if widget.file_path is None:
                    # Recolour the close cross for the new palette
                    self.add_close_button(widget)
        self.render_tab(self.tabs.currentIndex(), preserve_scroll=True)
        self._reveal_theme_change(cover)

    THEME_FADE_MS = 220
    # Longest the old look is held while a big preview renders off-thread
    THEME_HOLD_MS = 600

    def _cover_for_theme_change(self):
        if self._theme_cover is not None:
            # Switched again mid-fade: keep the cover, restart from its snapshot
            cover = self._theme_cover
            cover.fade.stop()
            cover.effect.setOpacity(1.0)
            return cover
        cover = QLabel(self)
        cover.setPixmap(self.grab())
        cover.setGeometry(self.rect())
        cover.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        cover.effect = QGraphicsOpacityEffect(cover)
        cover.effect.setOpacity(1.0)
        cover.setGraphicsEffect(cover.effect)
        cover.fade = QPropertyAnimation(cover.effect, b"opacity", cover)
        cover.fade.setDuration(self.THEME_FADE_MS)
        cover.fade.setEndValue(0.0)
        cover.fade.setEasingCurve(QEasingCurve.Type.InOutQuad)
        cover.fade.finished.connect(lambda: self._drop_theme_cover(cover))
        cover.show()
        cover.raise_()
        self._theme_cover = cover
        return cover

    def _reveal_theme_change(self, cover):
        self._stop_waiting_for_preview()
        cover.generation = getattr(cover, "generation", 0) + 1
        generation = cover.generation

        def start():
            if (self._theme_cover is cover and cover.generation == generation
                    and cover.fade.state() != QPropertyAnimation.State.Running):
                self._stop_waiting_for_preview()
                cover.fade.setStartValue(cover.effect.opacity())
                cover.fade.start()

        tab = self.current_tab()
        browser = tab.browser if tab is not None and not tab.editing else None
        if browser is not None and browser.loading:
            browser.preview_ready.connect(start, Qt.ConnectionType.SingleShotConnection)
            self._theme_wait = (browser, start)
            QTimer.singleShot(self.THEME_HOLD_MS, start)
        else:
            # One event-loop turn so the restyled widgets paint under the cover
            QTimer.singleShot(0, start)

    def _stop_waiting_for_preview(self):
        """Drop a fade still waiting on a preview.

        The timer can start the fade first, or another theme change can
        replace it; the connection would otherwise keep the callback, and
        the cover it holds, for as long as the browser lives.
        """
        wait, self._theme_wait = self._theme_wait, None
        if wait is not None:
            browser, start = wait
            try:
                browser.preview_ready.disconnect(start)
            except (TypeError, RuntimeError):
                pass  # Already fired, or the browser is gone

    def _drop_theme_cover(self, cover):
        if self._theme_cover is cover:
            self._theme_cover = None
        cover.deleteLater()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._theme_cover is not None:
            self._theme_cover.setGeometry(self.rect())

    def save_tab_order(self):
        if self._arranging or self.single_file:
            # load_docs putting tabs into the saved order, not the user
            return
        order = []
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            if isinstance(widget, DocumentTab) and widget.file_path:
                order.append(os.path.basename(widget.file_path))
            else:
                order.append(self.tabs.tabText(i))
        self.settings.setValue("tab_order", order)

    def save_last_tab(self, index):
        if index >= 0 and not self.single_file:
            self.settings.setValue("last_tab", self.tab_title(index))

    def tab_title(self, index):
        # The tab label carries a dirty marker, so ask the tab for its name
        widget = self.tabs.widget(index)
        if isinstance(widget, DocumentTab):
            return widget.title
        return self.tabs.tabText(index)

    def tab_hover_text(self, index):
        widget = self.tabs.widget(index)
        if isinstance(widget, DocumentTab):
            return widget.hover_text()
        return self.tabs.tabToolTip(index)

    def on_tab_changed(self, index):
        self.save_last_tab(index)
        self.render_tab(index)
        self.update_edit_ui()
        self.search_bar.refresh()

    # --- Search ---

    def current_view(self):
        tab = self.current_tab()
        return tab.current_view() if tab is not None else None

    def on_preview_ready(self):
        tab = self.current_tab()
        if tab is not None and self.sender() is tab and not tab.editing:
            self.search_bar.refresh()

    # --- Auto-refresh ---

    def handle_fs_change(self, dirty_files, dir_dirty):
        if dir_dirty:
            # The archive file lives in this folder, so a change here may be
            # somebody else's archiving rather than a new document
            self.archive_store.load()
            self.update_archive_ui()
            if self.single_file:
                # Only the one file counts, whatever else lands in its folder
                current = ({self.single_file} if os.path.isfile(self.single_file)
                           else set())
            else:
                try:
                    current = {os.path.join(self.docs_path, f)
                               for f in os.listdir(self.docs_path)
                               if f.endswith(".md")}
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
                if browser.saved_version is not None:
                    saved_version = browser.saved_version
                    browser.saved_version = None
                    try:
                        if disk_version(browser.file_path) == saved_version:
                            continue
                    except OSError:
                        pass
                browser.rendered = False
                self.sync_editor(browser)
                if i == self.tabs.currentIndex():
                    self.render_tab(i, preserve_scroll=True)

    def sync_editor(self, tab):
        """Show what another program wrote to an open, unedited editor.

        An editor with unsaved edits is left alone: saving it runs into the
        conflict check, which lets the user decide.
        """
        if not tab.editing or tab.is_dirty() or tab.file_path is None:
            return
        try:
            if disk_version(tab.file_path) == tab.editor_version:
                return
        except OSError:
            return
        editor = tab.editor
        position = editor.textCursor().position()
        scroll = editor.verticalScrollBar().value()
        if not self.reload_editor(tab):
            return
        cursor = editor.textCursor()
        cursor.setPosition(min(position, editor.document().characterCount() - 1))
        editor.setTextCursor(cursor)
        editor.verticalScrollBar().setValue(scroll)

    def load_docs(self, rerender=False):
        """Bring the tab bar in line with the docs folder.

        Tabs whose file is still there are kept as they are — scroll position,
        edit mode and unsaved edits included — and re-rendered only if the
        file changed on disk, or every one of them with `rerender`. Only tabs
        whose file has gone are closed, so only their edits need settling.
        """
        # First, so old-style entries have their files moved into archive/
        # before the folder is listed
        self.archive_store.prune()
        files, problem = self.list_docs()
        leaving = self.leaving_tabs(files)
        if not self.confirm_discarding_edits(leaving):
            return
        if leaving:
            # Saving a deleted document brings its file back, and its tab stays
            files, problem = self.list_docs()
            leaving = self.leaving_tabs(files)

        previous = self.tabs.currentWidget()
        # Block signals so we don't overwrite the 'last_tab' setting while
        # rearranging, and so moves don't save a half-built tab order
        self.tabs.blockSignals(True)
        self._arranging = True
        try:
            # Drop the tabs with nothing left to show: gone files, old notices
            for i in reversed(range(self.tabs.count())):
                widget = self.tabs.widget(i)
                if not isinstance(widget, DocumentTab) or any(widget is t for t in leaving):
                    self.tabs.removeTab(i)
                    widget.deleteLater()
            if any(previous is t for t in leaving) or not isinstance(previous, DocumentTab):
                previous = None

            if self.archive_drawer.isVisible():
                self.archive_drawer.rebuild()
            self.update_archive_ui()

            existing = {tab.file_path: tab for tab in self.document_tabs()
                        if tab.file_path is not None}
            order = []
            for filename in files:
                path = os.path.join(self.docs_path, filename)
                tab = existing.get(path)
                if tab is None:
                    tab = self.tabs.widget(self.add_tab(display_title(filename), path))
                elif rerender or (tab.rendered and self.changed_on_disk(tab)):
                    # Rendering is lazy: only the visible tab pays for this now
                    tab.rendered = False
                if tab.editing:
                    # render_tab skips editing tabs, so bring the editor up to date
                    self.sync_editor(tab)
                order.append(tab)
            # Never-saved documents keep their place after the folder's
            order += [tab for tab in self.document_tabs() if tab.file_path is None]
            for position, tab in enumerate(order):
                index = self.tabs.indexOf(tab)
                if index != position:
                    self.tabs.tabBar().moveTab(index, position)

            if problem is not None or not files:
                self.tabs.insertTab(0, self.notice(problem), "Error" if problem else "Info")

            # Watch the folder itself even when there is nothing to open, so
            # tabs appear as soon as files show up
            is_folder = os.path.isdir(self.docs_path)
            self.watcher.watch(self.docs_path if is_folder else None,
                               [tab.file_path for tab in order if tab.file_path])

            if previous is not None:
                self.tabs.setCurrentWidget(previous)
            else:
                # First load: back to where the last session left off
                target = self.settings.value("last_tab")
                for i in range(self.tabs.count()):
                    if target and self.tab_title(i) == target:
                        self.tabs.setCurrentIndex(i)
                        break
        finally:
            self._arranging = False
            self.tabs.blockSignals(False)
        # Signals were blocked, so render the visible tab now
        self.render_tab(self.tabs.currentIndex(), preserve_scroll=True)
        self.update_edit_ui()

    def list_docs(self):
        """The documents to show, in tab order, and why there are none if so."""
        if self.single_file:
            if os.path.isfile(self.single_file):
                return [os.path.basename(self.single_file)], None
            return [], f"File not found: {self.single_file}"
        if not os.path.isdir(self.docs_path):
            return [], (f"Not a folder: {self.docs_path}\n\nOpen the folder that "
                        "holds the documents, not a single file."
                        if os.path.exists(self.docs_path)
                        else f"Docs folder not found: {self.docs_path}")
        try:
            names = os.listdir(self.docs_path)
        except OSError as e:
            return [], f"Could not read the docs folder: {e}"
        files = sorted(f for f in names if f.endswith(".md"))
        saved_order = self.settings.value("tab_order", [])
        if saved_order:
            def sort_key(f):
                if f in saved_order:
                    return saved_order.index(f)
                if display_title(f) in saved_order:
                    return saved_order.index(display_title(f))
                return 999
            files.sort(key=sort_key)
        return files, None

    def leaving_tabs(self, files):
        """Open documents whose file is no longer among `files`."""
        wanted = {os.path.join(self.docs_path, f) for f in files}
        return [tab for tab in self.document_tabs()
                if tab.file_path is not None and tab.file_path not in wanted]

    @staticmethod
    def changed_on_disk(tab):
        try:
            return os.path.getmtime(tab.file_path) != tab.mtime
        except OSError:
            return True

    def notice(self, problem):
        """The placeholder page for an empty or unreadable folder."""
        archived = len(self.archive_store)
        text = problem or (f"Every document is archived ({archived}). "
                           f"Open the archive ({DRAWER_SHORTCUT}) to read one "
                           "or bring it back." if archived
                           else "No .md files found in docs folder.")
        label = QLabel(text)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet(f"color: {self.colors['text_main']}; font-size: 15px;")
        return label

    # --- Editing ---

    def document_tabs(self):
        return [tab for tab in (self.tabs.widget(i) for i in range(self.tabs.count()))
                if isinstance(tab, DocumentTab)]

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
        # The extra width is a right margin, so the cross doesn't sit on the
        # tab's rounded edge
        button.setFixedSize(QSize(24, 18))
        button.setAutoRaise(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip("Close this document (Ctrl+W)")
        button.setStyleSheet(f"""
            QToolButton {{
                border: none;
                border-radius: 9px;
                padding: 0px;
                margin-right: 6px;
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
        if self.single_file:
            return
        title = self.unique_untitled()
        index = self.add_tab(title, None)
        tab = self.tabs.widget(index)
        self.add_close_button(tab)
        self.tabs.setCurrentIndex(index)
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
        """Return a path for a never-saved document, or None on cancellation.

        It can only go directly into the docs folder: that is the folder the
        tab bar lists, so a file saved anywhere else would drop out of it at
        the next refresh.
        """
        typed = tab.title
        problem = None
        while True:
            # Hold off folder refreshes while the name is being typed
            with self.watcher.held():
                typed = ask_save_name(self, typed, self.colors, self.is_dark, problem)
            if typed is None:
                return None
            title = typed.strip()
            # The tab bar lists *.md, so that is the extension it gets
            if title.lower().endswith(".md"):
                title = title[:-3].rstrip()
            name = title + ".md"
            path = os.path.join(self.docs_path, name)
            if not title:
                problem = "Give the document a name."
            elif "/" in title or "\\" in title or title in (".", ".."):
                problem = "A name can't contain slashes."
            elif os.path.lexists(path):
                problem = (f"“{name}” already exists in the docs folder. "
                           "Pick another name.")
            elif self.archive_store.is_archived(name):
                problem = self.archived_name_problem(name)
            else:
                return path

    def adopt_saved_path(self, tab, path):
        tab.file_path = path
        if tab.browser is not None:
            tab.browser.file_path = path
            tab.browser.remember_zoom()
        name = os.path.basename(path)
        tab.title = display_title(name)
        index = self.tabs.indexOf(tab)
        self.tabs.tabBar().setTabButton(index, QTabBar.ButtonPosition.RightSide, None)
        self.on_dirty_changed(tab)

    def select_tab(self, number):
        """Bring the `number`th tab (counting from 1) to the front, if there is one."""
        if 1 <= number <= self.tabs.count():
            self.tabs.setCurrentIndex(number - 1)

    def current_tab(self):
        tab = self.tabs.currentWidget()
        return tab if isinstance(tab, DocumentTab) else None

    def zoom_in(self):
        tab = self.current_tab()
        if tab is not None:
            tab.zoom(1)

    def zoom_out(self):
        tab = self.current_tab()
        if tab is not None:
            tab.zoom(-1)

    def toggle_edit_mode(self):
        tab = self.current_tab()
        if tab is None:
            self.message("Nothing to edit", "This tab has no document to edit.", INFO)
            return

        if tab.editing:
            if not self.leave_edit_mode(tab):
                return
        else:
            if (isinstance(tab.read_error, NotUtf8Error)
                    and not self.offer_utf8_conversion(tab)):
                return
            if tab.browser is not None and tab.browser.verticalScrollBar().value():
                tab.browser.finish_loading()
            # The passage at the top of the view, to open the editor on
            line = (view_top_line(tab.browser, tab.rendered_source)
                    if tab.rendered_source is not None and tab.browser.verticalScrollBar().value() else 0)
            # Pick up anything written to the file since the last render
            if not tab.is_dirty() and not self.reload_editor(tab):
                return
            tab.set_editing(True)
            tab.editor.setFocus()
            self.later(tab, lambda: tab.editing and scroll_editor_to_line(tab.editor, line))

        self.update_edit_ui()
        self.search_bar.refresh()

    def leave_edit_mode(self, tab):
        """Switch a tab back to the rendered view. False means the user cancelled."""
        # Where the editing happened, taken before a save or discard resets it
        line, offset = editor_anchor(tab.editor)
        if tab.is_dirty():
            choice = self.ask_to_save(tab)
            if choice == CANCEL:
                return False
            if choice == SAVE:
                if not self.save_tab(tab):
                    return False
            else:
                tab.revert()
                tab.rendered = False
        tab.set_editing(False)
        self.render_tab(self.tabs.indexOf(tab))
        tab.browser.setFocus()
        # Deferred: the view only has its real size once it is shown again
        self.later(tab, lambda: self.scroll_view_to(tab, line, offset))
        return True

    def scroll_view_to(self, tab, line, offset=0):
        """Show the rendering of source `line`, `offset` pixels below the top."""
        if tab.rendered_source is not None and not tab.editing:
            tab.browser.finish_loading()
            scroll_view_to_line(tab.browser, tab.rendered_source, line, offset)

    def later(self, tab, callback):
        """Run `callback` once pending layout has settled, if `tab` still exists."""
        QTimer.singleShot(0, lambda: None if sip.isdeleted(tab) else callback())

    def ask_to_save(self, tab):
        return ask_save_changes(self, tab.title, self.colors, self.is_dark)

    def reload_editor(self, tab):
        """Load the file into the editor. False means it couldn't be read."""
        if tab.file_path is None:
            # Nothing on disk to go back to: an empty document is the baseline
            tab.set_editor_text("")
            self.on_dirty_changed(tab)
            return True
        try:
            text, version = read_versioned_text(tab.file_path)
        except NotUtf8Error as e:
            if tab.editing:
                self.message("Could not reload the editor", str(e), ERROR)
                return False
            # Re-encoded since the last render: show why, and offer to convert
            tab.read_error = e
            tab.rendered = False
            self.render_tab(self.tabs.indexOf(tab))
            return False
        except OSError as e:
            self.message("Could not read the file", str(e), ERROR)
            return False
        tab.editor_version = version
        tab.set_editor_text(text)
        self.on_dirty_changed(tab)
        return True

    def offer_utf8_conversion(self, tab):
        """Say only UTF-8 opens, and convert if asked. True once it's readable."""
        error = tab.read_error
        if not isinstance(error, NotUtf8Error):
            return error is None
        self._encoding_prompted[tab.file_path] = tab.mtime
        # With no encoding to convert from, the dialog only explains
        if (not ask_convert_to_utf8(self, tab.title, error, self.colors, self.is_dark)
                or error.encoding is None):
            return False
        try:
            convert_to_utf8(tab.file_path, error.encoding)
        except (OSError, ValueError) as e:
            self.message("Could not convert the file", str(e), ERROR)
            return False
        # The file was replaced, which drops it from the watcher
        self.watcher.rearm(tab.file_path)
        tab.rendered = False
        self.render_tab(self.tabs.indexOf(tab))
        return tab.read_error is None

    def save_current_file(self):
        tab = self.current_tab()
        if tab is not None and tab.editing:
            self.save_tab(tab)

    def save_tab(self, tab):
        is_new = tab.file_path is None
        path = self.choose_file_path(tab) if is_new else tab.file_path
        if not path:
            return False
        text = tab.editor.toPlainText()
        expected = tab.editor_version
        while True:
            try:
                destination = path if is_new else os.path.realpath(path)
                version = write_atomic(destination, text, expected_version=expected)
                break
            except DocumentChangedError as conflict:
                choice = ask_save_conflict(self, tab.title, conflict.version is not None)
                if choice == DISCARD:
                    self.reload_editor(tab)
                    tab.rendered = False
                if choice != SAVE:
                    return False
                expected = conflict.version
            except OSError as error:
                self.message("Could not save the file", str(error), ERROR)
                return False

        if is_new:
            self.adopt_saved_path(tab, path)
        tab.editor_version = tab.saved_version = version
        tab.mark_clean(text)
        self.watcher.rearm(tab.file_path)
        tab.rendered = False
        return True

    def on_dirty_changed(self, tab):
        dirty = tab.is_dirty()
        index = self.tabs.indexOf(tab)
        if index >= 0:
            self.tabs.setTabText(index, tab.title + (" •" if dirty else ""))
        if self.single_file:
            self.update_window_title(dirty)
        if tab is self.current_tab():
            self.update_edit_ui()

    def update_edit_ui(self):
        tab = self.current_tab()
        editing = tab is not None and tab.editing
        self.edit_btn.setEnabled(tab is not None)
        self.edit_btn.setText(" View" if editing else " Edit")
        self.edit_btn.setIcon(svg_icon("view" if editing else "edit",
                                       self.colors['text_main']))
        self.edit_btn.setToolTip("Back to the rendered view (Ctrl+E)" if editing
                                 else "Edit this file (Ctrl+E)")
        # Only offer Save when there is something to save
        self.save_action.setVisible(editing and tab.is_dirty())
        self.update_archive_ui()

    def confirm_discarding_edits(self, tabs=None):
        """Save or discard every dirty tab. False means the user cancelled."""
        for tab in (self.document_tabs() if tabs is None else tabs):
            if not tab.is_dirty():
                continue
            self.tabs.setCurrentIndex(self.tabs.indexOf(tab))
            choice = self.ask_to_save(tab)
            if choice == CANCEL:
                return False
            if choice == SAVE:
                if not self.save_tab(tab):
                    return False
            else:
                # Really throw the edits away: if a later tab is cancelled,
                # they must not stay in the editor looking saved
                tab.revert()
                self.on_dirty_changed(tab)
        return True

    # --- Archive ---

    def apply_archive_colors(self):
        self.archive_strip.apply_colors(self.colors, self.is_dark)
        self.archive_drawer.apply_colors(self.colors, self.is_dark)

    def update_archive_ui(self):
        """Keep the strip's count and the toolbar action in step."""
        self.archive_strip.set_state(len(self.archive_store),
                                     self.archive_drawer.isVisible())
        tab = self.current_tab()
        can_archive = tab is not None and tab.file_path is not None
        self.archive_btn.setEnabled(can_archive)
        if tab is not None and not can_archive:
            self.archive_btn.setToolTip("Save this document before archiving it")
        else:
            self.archive_btn.setToolTip(
                "Archive this document — it moves to the archive/ folder and "
                f"leaves the tab bar. {ARCHIVE_SHORTCUT} archives without asking.")

    def toggle_archive(self):
        if self.single_file:
            return
        if self.archive_drawer.isVisible():
            self.hide_archive()
        else:
            self.show_archive()

    def show_archive(self):
        if self.single_file:
            return
        # Show first, then fill: the preview only scrolls itself to the top
        # once it has a real size to lay the document out in
        self.archive_drawer.show()
        if self.body.sizes()[1] == 0:
            # Give the drawer a workable share of the window on its first open
            height = self.body.height()
            self.body.setSizes([int(height * 0.55), int(height * 0.45)])
        self.archive_drawer.rebuild()
        self.archive_drawer.list.setFocus()
        self.update_archive_ui()

    def hide_archive(self):
        self.archive_drawer.hide()
        self.update_archive_ui()

    def show_tab_menu(self, position):
        index = self.tabs.tabBar().tabAt(position)
        if index < 0:
            return
        tab = self.tabs.widget(index)

        menu = ContextMenu(self)
        menu.setToolTipsVisible(True)
        is_document = isinstance(tab, DocumentTab)
        rename = menu.addAction(
            f"Rename “{tab.title}”\t{RENAME_SHORTCUT}" if is_document
            else f"Rename\t{RENAME_SHORTCUT}")
        muted = self.is_dark and '#9aa5b1' or '#5d6d7e'
        rename.setIcon(svg_icon("edit", muted, 15))
        if is_document:
            rename.triggered.connect(lambda _, t=tab: self.rename_tab(t))
        else:
            rename.setEnabled(False)
        archive = menu.addAction(
            f"Archive “{tab.title}”\t{ARCHIVE_SHORTCUT}" if is_document
            else f"Archive\t{ARCHIVE_SHORTCUT}")
        archive.setIcon(svg_icon("archive", muted, 15))
        # A never-saved document has no file to archive, and a dialog would be
        # the wrong place to learn that, so the entry stays visibly disabled
        if is_document and tab.file_path is not None:
            archive.triggered.connect(lambda _, t=tab: self.archive_tab(t))
        else:
            archive.setEnabled(False)
            archive.setToolTip("Save this document before archiving it")
        copy_path = menu.addAction("Copy file path")
        copy_path.setIcon(svg_icon("copy", muted, 15))
        if is_document and tab.file_path is not None:
            copy_path.triggered.connect(
                lambda _, p=tab.file_path, i=index: self.copy_tab_path(p, i))
        else:
            copy_path.setEnabled(False)
            copy_path.setToolTip("Save this document to give it a file path")
        menu.addSeparator()
        delete = menu.addAction(
            f"Delete “{tab.title}”…" if is_document else "Delete…")
        delete.setIcon(svg_icon("discard", self.is_dark and '#e06c75' or '#c0392b', 15))
        if is_document and tab.file_path is not None and not self.single_file:
            delete.triggered.connect(lambda _, t=tab: self.delete_tab(t))
        else:
            delete.setEnabled(False)
            if is_document and tab.file_path is None:
                delete.setToolTip("Never saved: close it with its ✕ instead")
        menu.addSeparator()
        browse = menu.addAction(
            ("Hide archived documents" if self.archive_drawer.isVisible()
             else "Show archived documents") + f"\t{DRAWER_SHORTCUT}")
        browse.setIcon(svg_icon("unarchive", muted, 15))
        browse.triggered.connect(self.toggle_archive)
        menu.exec(self.tabs.tabBar().mapToGlobal(position))

    def copy_tab_path(self, path, index):
        QApplication.clipboard().setText(path)
        # Just under the tab the menu was opened on, so the note reads as
        # belonging to that document
        bar = self.tabs.tabBar()
        rect = bar.tabRect(index)
        anchor = bar.mapTo(self, rect.bottomLeft())
        show_toast(self, "File path copied", anchor, below=True)

    # --- Rename ---

    def rename_current(self):
        tab = self.current_tab()
        if tab is not None and not self.single_file:
            self.rename_tab(tab)

    def rename_tab(self, tab):
        """Rename a document's file in the docs folder.

        Unsaved edits stay in the editor: only the file's name changes. A
        never-saved document just gets a new tab label, which Save then
        suggests as its file name.
        """
        problem = None
        typed = None
        while True:
            typed = ask_rename(self, tab.title, self.colors, self.is_dark,
                               problem, typed)
            if typed is None:
                return
            title = typed.strip()
            # The tab bar lists *.md, so that is the extension it keeps
            if title.lower().endswith(".md"):
                title = title[:-3].rstrip()
            name = title + ".md"
            if title == tab.title:
                return
            if not title:
                problem = "Give the document a name."
            elif "/" in title or "\\" in title or title in (".", ".."):
                problem = "A name can't contain slashes."
            elif tab.file_path is None:
                if any(t.title == title for t in self.document_tabs() if t is not tab):
                    problem = f"Another tab is already called “{title}”."
                else:
                    break
            else:
                new_path = os.path.join(self.docs_path, name)
                if os.path.exists(new_path) and not self.same_file(new_path, tab.file_path):
                    problem = (f"“{name}” already exists in the docs folder. "
                               "Pick another name.")
                elif self.archive_store.is_archived(name):
                    problem = self.archived_name_problem(name)
                else:
                    break

        if tab.file_path is None:
            tab.title = title
            self.on_dirty_changed(tab)
            return

        old_path = tab.file_path
        try:
            before = disk_version(old_path)
            os.rename(old_path, new_path)
        except OSError as e:
            self.message("Could not rename the file", str(e), ERROR)
            return

        if before is not None and tab.editor_version == before:
            # Renaming updates ctime. Keep a previously current editor current.
            try:
                after = disk_version(new_path)
            except OSError:
                after = None
            if after is not None and before[:-1] == after[:-1]:
                tab.editor_version = after

        old_key, new_key = zoom_key(old_path), zoom_key(new_path)
        if self.settings.contains(old_key):
            self.settings.setValue(new_key, self.settings.value(old_key))
        else:
            self.settings.remove(new_key)
        self.settings.remove(old_key)
        tab.file_path = new_path
        if tab.browser is not None:
            tab.browser.file_path = new_path
        tab.title = title
        if old_path in self._encoding_prompted:
            self._encoding_prompted[new_path] = self._encoding_prompted.pop(old_path)
        self.on_dirty_changed(tab)
        # Keep its place in the tab bar, and reopen on it if it was in front
        self.save_tab_order()
        if tab is self.current_tab():
            self.save_last_tab(self.tabs.indexOf(tab))
        # Re-arm the watcher on the new path
        self.load_docs()

    @staticmethod
    def archived_name_problem(name):
        # Taking it would leave the archived one nowhere to come back to
        return (f"An archived document is called “{name}”. Pick another name, "
                "or unarchive or delete that one first.")

    @staticmethod
    def same_file(a, b):
        try:
            return os.path.samefile(a, b)
        except OSError:
            return False

    def archive_current(self, confirm=False):
        """Archive the document in front.

        Not in single-file mode, which has no archive.
        Clicking asks first — the button acts on whichever tab happens to be
        open, so the dialog is where you find out which one that is. The
        shortcut is the deliberate path and archives straight away.
        """
        tab = self.current_tab()
        if tab is None or self.single_file:
            return
        if tab.file_path is None:
            self.message(
                "Save it first",
                f"“{tab.title}” has not been saved yet, so there is no file to "
                "archive. Save it first (Ctrl+S).", INFO)
            return
        if confirm and not ask_archive(self, tab.title, tab.file_path,
                                       self.colors, self.is_dark,
                                       ARCHIVE_SHORTCUT, DRAWER_SHORTCUT):
            return
        self.archive_tab(tab)

    def archive_tab(self, tab):
        """Move a document into the archive folder, out of the tab bar."""
        if tab.file_path is None:
            return
        # The tab is about to disappear, so settle its edits first
        if not self.confirm_discarding_edits([tab]):
            return
        name = os.path.basename(tab.file_path)
        try:
            self.archive_store.archive(name)
        except ArchiveError as e:
            self.message("Could not archive", str(e), ERROR)
            return
        self.load_docs()
        if self.archive_drawer.isVisible():
            # Show what was just put away, so archiving is never a blind action
            self.archive_drawer.rebuild(select=name)

    # --- Delete ---

    def delete_tab(self, tab):
        """Move an open document's file to the trash, after asking."""
        if tab.file_path is None or self.single_file:
            return
        if not ask_delete(self, tab.title, tab.file_path, self.colors,
                          self.is_dark, dirty=tab.is_dirty()):
            return
        # The edits go with the file: left dirty, the tab would offer to save
        # them as it closes, and saving would bring the file back
        if tab.is_dirty():
            tab.revert()
        self.trash_document(tab.file_path)

    def delete_archived(self, name):
        """Move an archived document's file to the trash, after asking."""
        path = self.archive_store.file_path(name)
        if not ask_delete(self, display_title(name), path, self.colors, self.is_dark):
            return
        drawer = self.archive_drawer
        row = drawer.list.currentRow()
        if not self.trash_document(path):
            return
        # Land on the neighbour, as unarchiving does
        remaining = [e["file"] for e in self.archive_store.entries()]
        drawer.rebuild(select=remaining[min(row, len(remaining) - 1)]
                       if remaining else None)

    def trash_document(self, path):
        moved, _ = QFile.moveToTrash(path)
        if not moved:
            self.message("Could not delete",
                         f"Could not move the file to the trash:\n{path}", ERROR)
            return False
        name = os.path.basename(path)
        self.settings.remove(zoom_key(path))
        self._encoding_prompted.pop(path, None)
        if self.same_file(os.path.dirname(path), self.archive_store.folder):
            self.archive_store.forget(name)
        # Closes the tab, prunes the archive and refreshes the drawer
        self.load_docs()
        return True

    def on_unarchived(self, name):
        """A document came back out of the drawer; put its tab back."""
        self.load_docs()
        title = display_title(name)
        for i in range(self.tabs.count()):
            if self.tab_title(i) == title:
                self.tabs.setCurrentIndex(i)
                break

    def closeEvent(self, event):
        if self.confirm_discarding_edits():
            event.accept()
        else:
            event.ignore()
    def add_tab(self, title, file_path):
        # Create the tab without rendering; content is converted lazily
        # the first time the tab is shown (see render_tab)
        tab = DocumentTab(file_path, title, self.is_dark, colors=self.colors, settings=self.settings)
        tab.preview_ready.connect(self.on_preview_ready)
        tab.dirty_changed.connect(lambda: self.on_dirty_changed(tab))
        if file_path is None:
            tab.set_editing(True)
        return self.tabs.addTab(tab, title)

    def render_tab(self, index, preserve_scroll=False):
        tab = self.tabs.widget(index)
        if not isinstance(tab, DocumentTab) or tab.rendered or tab.editing:
            return
        browser = tab.ensure_browser()

        tab.read_error = None
        if tab.file_path is None:
            # Never saved: the buffer is the only copy there is
            md_content = tab.editor.toPlainText()
        else:
            try:
                tab.mtime = os.path.getmtime(tab.file_path)
                md_content = read_text(tab.file_path)
            except NotUtf8Error as e:
                tab.read_error = e
                md_content = (f"# Only UTF-8 files can be opened\n\n"
                              f"`{os.path.basename(tab.file_path)}` is "
                              + (f"{e.encoding_name}, not UTF-8. Press **Edit** "
                                 "to convert it." if e.encoding else
                                 "not text that can be converted to UTF-8."))
            except OSError as e:
                tab.read_error = e
                md_content = f"# Error\n\nCould not read file: `{e}`"

        scroll_pos = browser.verticalScrollBar().value() if preserve_scroll else 0
        if "mermaid" in md_content:
            from . import mermaid
            mermaid.warm_up(md_content, "dark" if self.is_dark else "default")
        passage = opening_passage(md_content) if tab.read_error is None else None
        if passage is None:
            browser.setHtml(self.render_markdown(md_content))
        else:
            # Keep the current page in place on refresh. On first open, give
            # Qt a small document it can lay out and paint immediately.
            if browser.document().isEmpty():
                browser.setHtml(self.render_markdown(passage))
            browser.load_in_background(md_content, self.render_options())
        if preserve_scroll:
            browser.verticalScrollBar().setValue(scroll_pos)
        tab.rendered_source = md_content if tab.read_error is None else None
        tab.rendered = True
        if tab is self.current_tab():
            self.search_bar.refresh()

        if (isinstance(tab.read_error, NotUtf8Error)
                and self._encoding_prompted.get(tab.file_path) != tab.mtime):
            # Asked once per version of the file, after the page is on screen
            self._encoding_prompted[tab.file_path] = tab.mtime
            self.later(tab, lambda: tab is self.current_tab()
                       and self.offer_utf8_conversion(tab))

    def render_markdown(self, md_content):
        """Markdown to a themed HTML document, for tabs and the archive alike."""
        return convert_markdown(md_content, *self.render_options())

    def render_options(self):
        return self.get_html_style(), self.colors['table_row_even'], self.colors['code_text'], self.is_dark

    def get_html_style(self):
        if self._html_style is None:
            self._html_style = markdown_css(self.colors, self.is_dark)
        return self._html_style

