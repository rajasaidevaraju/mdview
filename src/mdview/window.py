"""The main window: the explorer, theming, file watching and edit mode."""

import csv
import io
import os
from urllib.parse import quote

from PyQt6 import sip
from PyQt6.QtCore import (QPersistentModelIndex, QEasingCurve, QEvent, QFile, QObject, QPropertyAnimation, Qt,
                          QSettings, QSize, QTimer, QUrl)
from PyQt6.QtGui import QDesktopServices, QGuiApplication, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QApplication, QFileDialog, QGraphicsOpacityEffect,
                             QLabel,
                             QMainWindow, QPushButton, QSizePolicy,
                             QSplitter, QStackedWidget, QTabWidget,
                             QToolBar,
                             QVBoxLayout, QWidget)

from .archive import ARCHIVE_DIRNAME, ArchiveError, ArchiveStore
from .archive_panel import ArchiveButton, ArchiveDrawer
from .browser import carry_zoom, migrate_zooms, zoom_key
from .context_menu import ContextMenu, restyle_text_field_menus
from .dialogs import (CANCEL, DISCARD, ERROR, INFO, SAVE, ask_archive, ask_save_conflict,
                      ask_convert_to_utf8, ask_delete, ask_delete_folder,
                      ask_delete_several, ask_folder_name, ask_rename, ask_save_changes,
                      ask_save_name, show_message)
from .document_tab import DocumentTab
from .explorer import DOCUMENT, FOLDER, KIND, PAYLOAD, DocExplorer, is_within, parent_folder
from .floating import SheetCorner
from .icons import svg_icon
from .paths import PROJECT_ROOT
from .render import convert_markdown, opening_passage, warm_up
from .scroll_sync import (editor_anchor, scroll_editor_to_line,
                          scroll_view_to_line, view_top_line)
from .search import SearchBar
from .shortcuts import (ARCHIVE_SHORTCUT, COPY_FOLDER_SHORTCUT, DRAWER_SHORTCUT,
                        OPEN_FOLDER_SHORTCUT,
                        EXPLORER_SHORTCUT, RENAME_SHORTCUT, SHORTCUTS_SHORTCUT,
                        register_shortcuts, show_shortcuts)
from .styles import (app_stylesheet,
                     markdown_css, tooltip_stylesheet)
from .terminal import open_terminal
from .textfiles import (WINDOWS, DocumentChangedError, NotUtf8Error, convert_to_utf8,
                        disk_version, in_format_of, read_text, read_versioned_text,
                        system_name_problem, write_atomic)
from .theme import effective_dark_mode, theme_colors
from .theme_picker import ThemePicker
from .titlebar import FramelessWindow, WindowControls
from .toast import show_toast
from .watcher import DocsWatcher
from .welcome import LoadingPage, WelcomePage



# Width of the explorer until it is resized
EXPLORER_WIDTH = 240
# The window's size until it is resized
WINDOW_SIZE = QSize(1100, 800)
# Rendered pages kept in memory, a few MB each and far more for a long one;
# the documents viewed longest ago are rendered again when next shown
MAX_VIEWS = 8


def display_title(filename):
    """A document's name as listed: its file name without the .md extension."""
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

        With `single_file`, open just that document: no explorer, archive or
        folder actions, and nothing about the docs folder is remembered.

        With `load_after_paint`, the documents are loaded once the window is
        on screen, so it appears without waiting for the first render."""
        super().__init__()
        restyle_text_field_menus()
        self.single_file = os.path.abspath(single_file) if single_file else None
        if self.single_file:
            docs_path = os.path.dirname(self.single_file)
            missing = None
        if docs_path:
            # One spelling throughout: Windows takes / and \ alike
            docs_path = os.path.abspath(docs_path)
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
        # Documents with a rendered page, the one viewed last at the end
        self._viewed = []

        self.settings = QSettings("Niruthi", "MdView")
        migrate_zooms(self.settings)
        
        self.theme_mode = self.settings.value("theme_mode", "System")
        self.is_dark = effective_dark_mode(self.theme_mode)
        self.apply_theme_colors()
        
        self.icon_path = os.path.join(PROJECT_ROOT, "logo.svg")
        self.update_window_title()
        self.setWindowIcon(QIcon(self.icon_path))
        self.restore_window_size()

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
        # The toolbar is the title bar too: one row, as in VS Code
        self.frameless = FramelessWindow(self, self.toolbar)

        # Icon only, as the panel it shows or hides is plain to see
        self.explorer_btn = QPushButton()
        self.explorer_btn.setToolTip(f"Show or hide the explorer ({EXPLORER_SHORTCUT})")
        self.explorer_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.explorer_btn.clicked.connect(self.toggle_explorer)
        self.explorer_action = self.toolbar.addWidget(self.explorer_btn)

        self.new_btn = QPushButton(" New")
        self.new_btn.setObjectName("newDocument")
        self.new_btn.setToolTip("New document (Ctrl+N)")
        self.new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_btn.clicked.connect(lambda: self.new_document())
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

        self.refresh_btn = QPushButton()
        self.refresh_btn.setToolTip("Reload the documents from disk")
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        # An explicit refresh re-reads everything, images in media/ included
        self.refresh_btn.clicked.connect(lambda: self.load_docs(rerender=True))
        self.toolbar.addWidget(self.refresh_btn)

        self.terminal_btn = QPushButton()
        self.terminal_btn.setToolTip(f"Open a terminal in {self.project_path}")
        self.terminal_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.terminal_btn.clicked.connect(self.open_project_terminal)
        self.toolbar.addWidget(self.terminal_btn)

        self.folder_btn = QPushButton()
        self.folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.folder_btn.clicked.connect(self.choose_folder)
        self.folder_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.folder_btn.customContextMenuRequested.connect(self.show_folder_menu)
        self.folder_action = self.toolbar.addWidget(self.folder_btn)

        self.search_bar = SearchBar(self.current_view)
        self.search_bar.apply_colors(self.colors, self.is_dark)

        # Holds one page per document; the explorer is how you move between
        # them, so its own tab bar is never shown
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(False)
        self.tabs.tabBar().hide()
        self.tabs.currentChanged.connect(self.on_tab_changed)

        self.explorer = DocExplorer()
        self.explorer.setMinimumWidth(160)
        self.explorer.apply_colors(self.colors, self.is_dark)
        self.explorer.activated.connect(self.show_document)
        self.explorer.new_document_requested.connect(self.new_document)
        self.explorer.new_folder_requested.connect(self.new_folder)
        self.explorer.expansion_changed.connect(self.save_expanded_folders)
        self.explorer.is_starred = self.is_starred
        tree = self.explorer.tree
        tree.triple_clicked.connect(self.toggle_star)
        tree.tooltip_provider = self.explorer_hover_text
        tree.move_requested.connect(self.move_item)
        tree.reorder_requested.connect(self.reorder_document)
        tree.several_moved.connect(self.move_documents)
        tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        tree.customContextMenuRequested.connect(self.show_explorer_menu)
        for key, slot in ((Qt.Key.Key_Delete, self.delete_explorer_selection),
                          (Qt.Key.Key_F2, self.rename_explorer_selection)):
            QShortcut(QKeySequence(key), tree, slot,
                      context=Qt.ShortcutContext.WidgetShortcut)
        # Folders seen at the last listing, relative to the docs folder
        self._folders = []
        # Starred documents, relative to the docs folder
        self._starred = set()
        self.restore_expanded_folders()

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

        # Find works on the document in front, so it sits over the documents
        # rather than across the explorer too
        documents = QWidget()
        documents.setObjectName("documents")
        documents.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        documents_layout = QVBoxLayout(documents)
        # Room for the sheet's outline
        documents_layout.setContentsMargins(1, 1, 0, 0)
        documents_layout.setSpacing(0)
        documents_layout.addWidget(self.search_bar)
        documents_layout.addWidget(self.body, 1)
        self.sheet_corner = SheetCorner(documents)

        self.sidebar_split = QSplitter(Qt.Orientation.Horizontal)
        self.sidebar_split.setObjectName("sidebarSplit")
        self.sidebar_split.setChildrenCollapsible(False)
        self.sidebar_split.setHandleWidth(4)
        self.sidebar_split.addWidget(self.explorer)
        self.sidebar_split.addWidget(documents)
        self.sidebar_split.setStretchFactor(0, 0)
        self.sidebar_split.setStretchFactor(1, 1)
        width = int(self.settings.value("explorer_width", EXPLORER_WIDTH))
        self.sidebar_split.setSizes([width, max(400, self.width() - width)])
        self.sidebar_split.splitterMoved.connect(self.save_explorer_width)
        self.explorer.setVisible(
            str(self.settings.value("explorer_visible", True)).lower() != "false")
        self.layout.addWidget(self.sidebar_split, 1)

        self.watcher = DocsWatcher(self)
        self.watcher.changed.connect(self.handle_fs_change)

        self.document_shortcuts = register_shortcuts(self)
        
        # Empty space between the commands and the theme picker: a press on
        # it drags the window
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.toolbar.addWidget(spacer)

        # The archive drawer's toggle, with the count of what is in it
        self.archive_toggle = ArchiveButton()
        self.archive_toggle.clicked.connect(self.toggle_archive)
        self.archive_toggle_action = self.toolbar.addWidget(self.archive_toggle)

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
        self.theme_combo.mode_changed.connect(self.change_theme)
        self.toolbar.addWidget(self.theme_combo)
        self.window_controls = WindowControls(self)
        self.toolbar.addWidget(self.window_controls)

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
        # The "System" theme follows the desktop while the app is open
        QGuiApplication.styleHints().colorSchemeChanged.connect(self.system_theme_changed)
        # A hidden widget can't take the focus, and Qt would then give it, with
        # a focus ring, to a toolbar button. The pages hold it until the
        # documents are there
        self.pages.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.pages.setFocus()
        if self.loading is None:
            self.focus_documents()

    def focus_documents(self):
        """Hand the focus the pages held to the explorer, so arrow keys move
        between documents from the start, or to a document on its own."""
        if self.focusWidget() is not self.pages or not self.docs_path:
            return
        view = self.current_view() if self.single_file else self.explorer.tree
        if view is not None:
            view.setFocus()

    # --- Window size ---

    def restore_window_size(self):
        """Open at the size of the last session, if it still fits the screen."""
        size = self.settings.value("window_size")
        if not isinstance(size, QSize) or not size.isValid():
            size = WINDOW_SIZE
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            size = size.boundedTo(screen.availableSize())
        self.resize(size)
        if str(self.settings.value("window_maximized", False)).lower() == "true":
            self.setWindowState(Qt.WindowState.WindowMaximized)

    def save_window_size(self):
        self.settings.setValue("window_maximized", self.isMaximized())
        normal = self.normalGeometry().size() if self.isMaximized() else self.size()
        if normal.isValid():
            self.settings.setValue("window_size", normal)

    # --- Docs folder ---

    def finish_loading_page(self):
        """Load the documents behind the loading page, then swap it out."""
        self.load_docs()
        self.show_folder_state()
        self.pages.removeWidget(self.loading)
        self.loading.deleteLater()
        self.loading = None
        self.focus_documents()

    def enter_single_file_mode(self):
        """One document on its own: hide everything that is about a folder."""
        self.explorer.hide()
        self.archive_toggle_action.setVisible(False)
        for action in (self.explorer_action, self.new_action, self.archive_action,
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
                       self.archive_btn, self.terminal_btn, self.explorer_btn):
            widget.setEnabled(has_folder)
        self.explorer.set_folder_name(
            os.path.basename(os.path.normpath(self.docs_path)) if has_folder else "")
        for shortcut in self.document_shortcuts:
            shortcut.setEnabled(has_folder)
        self.folder_btn.setToolTip(
            f"Docs folder: {self.docs_path}\nClick to switch folder; right-click "
            f"to open it in Files ({OPEN_FOLDER_SHORTCUT}) or copy its path"
            if has_folder else "Choose the folder with your markdown documents")
        self.terminal_btn.setToolTip(f"Open a terminal in {self.project_path}"
                                     if has_folder else "")

    def show_folder_menu(self, position):
        menu = ContextMenu(self)
        muted = self.is_dark and '#9aa5b1' or '#5d6d7e'
        reveal = menu.addAction(f"Open in Files\t{OPEN_FOLDER_SHORTCUT}")
        reveal.setIcon(svg_icon("external-link", muted, 15))
        reveal.setEnabled(bool(self.docs_path))
        reveal.triggered.connect(self.open_folder_in_files)
        copy = menu.addAction(f"Copy folder path\t{COPY_FOLDER_SHORTCUT}")
        copy.setIcon(svg_icon("copy", muted, 15))
        copy.setEnabled(bool(self.docs_path))
        copy.triggered.connect(self.copy_folder_path)
        menu.addSeparator()
        # Another folder becomes the source of the explorer
        other = menu.addAction("Switch folder…")
        other.setIcon(svg_icon("repeat", muted, 15))
        other.triggered.connect(self.choose_folder)
        menu.exec(self.folder_btn.mapToGlobal(position))

    def open_folder_in_files(self):
        """Show the docs folder (a lone file's folder) in the file manager."""
        if self.docs_path and os.path.isdir(self.docs_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.docs_path))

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
        """Switch over to another docs folder."""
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
        self._folders = []
        self.archive_store.set_folder(path)
        self.restore_expanded_folders()
        if self.archive_drawer.isVisible():
            self.hide_archive()
        # The welcome page's button is about to go, focus and all
        self.pages.setFocus()
        self.show_folder_state()
        self.load_docs()
        self.focus_documents()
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
            self.explorer_btn: ("sidebar", foreground),
            self.new_btn: ("plus", self.colors['tonal_text']),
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
        self.window_controls.apply_colors(self.colors)
        self.sheet_corner.apply_colors(self.colors)

    def apply_theme_colors(self):
        self.colors = theme_colors(self.is_dark)

    def apply_qss(self):
        self.setStyleSheet(app_stylesheet(self.colors, self.is_dark))
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(tooltip_stylesheet(self.colors, self.is_dark))

    def system_theme_changed(self, *_):
        # Once the event loop turns, when the new palette is in place too
        QTimer.singleShot(0, self.follow_system_theme)

    def follow_system_theme(self):
        if self.theme_mode == "System" and effective_dark_mode("System") != self.is_dark:
            self.change_theme("System")

    def change_theme(self, mode):
        if effective_dark_mode(mode) == self.is_dark:
            # Say, from System to Dark on a dark desktop: nothing looks different
            self.theme_mode = mode
            self.settings.setValue("theme_mode", mode)
            self.style_theme_combo()
            return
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
        self.explorer.apply_colors(self.colors, self.is_dark)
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

    def save_last_tab(self, index):
        """Remember the document in front, to reopen on it next time."""
        widget = self.tabs.widget(index) if index >= 0 else None
        if (self.single_file or self._arranging or not isinstance(widget, DocumentTab)
                or widget.file_path is None):
            return
        self.settings.setValue("last_tab", self.relpath(widget.file_path))

    # --- Paths ---

    def relpath(self, path):
        """`path` relative to the docs folder, with "/" between its parts."""
        return os.path.relpath(path, self.docs_path).replace(os.sep, "/")

    def folder_path(self, rel):
        """The absolute path of a folder given relative to the docs folder."""
        return os.path.join(self.docs_path, *rel.split("/")) if rel else self.docs_path

    def abs_path(self, rel):
        return os.path.join(self.docs_path, *rel.split("/"))

    def tab_folder(self, tab):
        """The subfolder a document is in, relative to the docs folder."""
        return parent_folder(self.relpath(tab.file_path))

    def on_tab_changed(self, index):
        self.save_last_tab(index)
        self.explorer.select_tab(self.current_tab())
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
            if self.archive_store.folder and os.path.isdir(self.archive_store.folder):
                self.watcher.watch_folder(self.archive_store.folder)
            if self.single_file:
                # Only the one file counts, whatever else lands in its folder
                current = ({self.single_file} if os.path.isfile(self.single_file)
                           else set())
                folders = []
            else:
                files, folders, _ = self.scan_docs()
                current = {self.abs_path(f) for f in files}
            open_files = {tab.file_path for tab in self.document_tabs()
                          if tab.file_path is not None}
            if (current != open_files or folders != self._folders
                    or self.archive_store.out_of_step()):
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
        """Bring the open documents and the explorer in line with the docs folder.

        Tabs whose file is still there are kept as they are — scroll position,
        edit mode and unsaved edits included — and re-rendered only if the
        file changed on disk, or every one of them with `rerender`. Only tabs
        whose file has gone are closed, so only their edits need settling.
        """
        # First, so old-style entries have their files moved into archive/
        # before the folder is listed
        self.archive_store.prune()
        files, folders, problem = self.scan_docs()
        leaving = self.leaving_tabs(files)
        if not self.confirm_discarding_edits(leaving):
            return
        if leaving:
            # Saving a deleted document brings its file back, and its tab stays
            files, folders, problem = self.scan_docs()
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
            # Never-saved documents first, where the explorer lists them
            order = [tab for tab in self.document_tabs() if tab.file_path is None]
            for rel in files:
                path = self.abs_path(rel)
                tab = existing.get(path)
                if tab is None:
                    tab = self.tabs.widget(self.add_tab(
                        display_title(os.path.basename(rel)), path))
                elif rerender or (tab.rendered and self.changed_on_disk(tab)):
                    # Rendering is lazy: only the visible tab pays for this now
                    tab.rendered = False
                if tab.editing:
                    # render_tab skips editing tabs, so bring the editor up to date
                    self.sync_editor(tab)
                order.append(tab)
            for position, tab in enumerate(order):
                index = self.tabs.indexOf(tab)
                if index != position:
                    self.tabs.tabBar().moveTab(index, position)

            if problem is not None or not files:
                self.tabs.insertTab(0, self.notice(problem), "Error" if problem else "Info")

            # Watch the folders themselves even when there is nothing to open,
            # so documents appear as soon as files show up
            self._folders = folders
            if self.single_file:
                directories = [self.docs_path]
            elif os.path.isdir(self.docs_path):
                directories = [self.docs_path] + [self.folder_path(f) for f in folders]
                # Documents can be moved in and out of the archive by hand
                if os.path.isdir(self.archive_store.folder):
                    directories.append(self.archive_store.folder)
            else:
                directories = []
            self.watcher.watch(directories,
                               [tab.file_path for tab in order if tab.file_path])

            if previous is not None:
                self.tabs.setCurrentWidget(previous)
            else:
                # First load: back to where the last session left off. Older
                # versions remembered the name without its folder or .md
                target = self.settings.value("last_tab")
                for tab in order:
                    if target and tab.file_path and (
                            self.relpath(tab.file_path) == target
                            or tab.title == target):
                        self.tabs.setCurrentWidget(tab)
                        break
        finally:
            self._arranging = False
            self.tabs.blockSignals(False)
        self.refresh_explorer()
        # Signals were blocked, so render the visible tab now
        self.render_tab(self.tabs.currentIndex(), preserve_scroll=True)
        self.update_edit_ui()

    # --- Document order ---

    def document_order_key(self):
        """Settings key for the order of this docs folder's documents."""
        return "document_order/" + quote(os.path.abspath(self.docs_path), safe="")

    def saved_document_order(self):
        """Documents, relative to the docs folder, in the order they were
        arranged by dragging; earlier ones are listed first in their folder.

        Before the explorer, tabs were dragged into an order saved by file
        name alone, for the documents at the top of the folder: that order
        stands until the first drag in the explorer.
        """
        if self.single_file or not self.docs_path:
            return []
        key = self.document_order_key()
        if self.settings.contains(key):
            return self.settings.value(key, [], type=list)
        return [name for name in self.settings.value("tab_order", [], type=list)
                if name.endswith(".md")]

    def save_document_order(self, order):
        self.settings.setValue(self.document_order_key(), list(order))

    def place_document(self, rel, before=None):
        """Save the order with `rel` in front of the document `before` (both
        relative to the docs folder), or at the end of its folder with None."""
        files, _, _ = self.scan_docs()
        order = [f for f in files if f != rel]
        if before in order:
            order.insert(order.index(before), rel)
        else:
            order.append(rel)
        self.save_document_order(order)

    def follow_document_order(self, old, new):
        """Keep the saved place of a file or folder moved from `old` to `new`."""
        key = self.document_order_key()
        if not self.settings.contains(key):
            return
        order = self.settings.value(key, [], type=list)
        self.save_document_order(new + rel[len(old):] if is_within(rel, old) else rel
                                 for rel in order)

    def reorder_document(self, tab, folder, before):
        """A document dropped in front of `before` (None: the end) in `folder`."""
        if tab.file_path is None or (before is not None and before.file_path is None):
            return
        before_rel = self.relpath(before.file_path) if before is not None else None
        if self.tab_folder(tab) != folder:
            self.move_item(DOCUMENT, tab, folder, before_rel)
            return
        self.place_document(self.relpath(tab.file_path), before_rel)
        self.load_docs()

    def list_docs(self):
        """The documents to show, in explorer order, and why there are none if so."""
        files, _, problem = self.scan_docs()
        return files, problem

    def scan_docs(self):
        """Every document under the docs folder, and the folders that group them.

        Returns (files, folders, problem). Paths are relative to the docs
        folder, with "/" between their parts, in the order the explorer lists
        them: in each folder its subfolders come first, alphabetically, then
        its documents, in the order they were dragged into (see
        saved_document_order) and alphabetically after that. Folders are
        listed before what is inside them.
        The archive and hidden folders are left out, and linked folders are
        not followed, so a link can't make the walk go round in circles.
        """
        if self.single_file:
            if os.path.isfile(self.single_file):
                return [os.path.basename(self.single_file)], [], None
            return [], [], f"File not found: {self.single_file}"
        if not os.path.isdir(self.docs_path):
            return [], [], (f"Not a folder: {self.docs_path}\n\nOpen the folder that "
                            "holds the documents, not a single file."
                            if os.path.exists(self.docs_path)
                            else f"Docs folder not found: {self.docs_path}")
        files, folders = [], []
        rank = {rel: i for i, rel in enumerate(self.saved_document_order())}

        def document_key(rel):
            position = rank.get(rel)
            if position is None:
                return 1, 0, os.path.basename(rel).casefold()
            return 0, position, ""

        def walk(rel):
            with os.scandir(self.folder_path(rel)) as entries:
                subfolders, documents = [], []
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name.startswith(".") or (
                                not rel and entry.name == ARCHIVE_DIRNAME):
                            continue
                        subfolders.append(entry.name)
                    elif entry.name.endswith(".md") and entry.is_file():
                        documents.append(entry.name)
            for name in sorted(subfolders, key=str.casefold):
                sub = f"{rel}/{name}" if rel else name
                folders.append(sub)
                try:
                    walk(sub)
                except OSError:
                    # An unreadable subfolder is shown, but empty
                    pass
            files.extend(sorted((f"{rel}/{name}" if rel else name for name in documents),
                                key=document_key))

        try:
            walk("")
        except OSError as e:
            return [], [], f"Could not read the docs folder: {e}"
        return files, folders, None

    def leaving_tabs(self, files):
        """Open documents whose file is no longer among `files`."""
        wanted = {self.abs_path(f) for f in files}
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
        # Coloured by the window's style sheet, so it follows the theme
        label.setObjectName("notice")
        label.setWordWrap(True)
        return label

    # --- Editing ---

    def document_tabs(self):
        return [tab for tab in (self.tabs.widget(i) for i in range(self.tabs.count()))
                if isinstance(tab, DocumentTab)]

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
        self.refresh_explorer()
        self.update_edit_ui()
        return True

    def new_document(self, folder=None):
        """Open an empty, unsaved document; Save asks what to call it.

        It is saved into `folder` (relative to the docs folder), or by default
        the folder picked in the explorer, which is the one the document in
        front is in.
        """
        if self.single_file or not self.docs_path:
            return
        if folder is None:
            folder = self.explorer.current_folder()
        title = self.unique_untitled()
        index = self.add_tab(title, None)
        tab = self.tabs.widget(index)
        tab.save_folder = folder
        # After the other never-saved ones, at the top, as the explorer lists them
        unsaved = sum(1 for t in self.document_tabs() if t.file_path is None) - 1
        self.tabs.tabBar().moveTab(index, unsaved)
        self.refresh_explorer()
        self.tabs.setCurrentWidget(tab)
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

        It goes into the folder it was made for, inside the docs folder: that
        is what the explorer lists, so a file saved anywhere else would drop
        out of it at the next refresh. If that folder has gone since, it goes
        into the docs folder itself.
        """
        typed = tab.title
        problem = None
        folder = getattr(tab, "save_folder", "")
        if not os.path.isdir(self.folder_path(folder)):
            folder = ""
        while True:
            # Hold off folder refreshes while the name is being typed
            with self.watcher.held():
                typed = ask_save_name(self, typed, self.colors, self.is_dark, problem,
                                      folder)
            if typed is None:
                return None
            title = typed.strip()
            # The explorer lists *.md, so that is the extension it gets
            if title.lower().endswith(".md"):
                title = title[:-3].rstrip()
            name = title + ".md"
            path = os.path.join(self.folder_path(folder), name)
            if not title:
                problem = "Give the document a name."
            elif "/" in title or "\\" in title or title in (".", ".."):
                problem = "A name can't contain slashes."
            elif system_name_problem(name):
                problem = system_name_problem(name)
            elif os.path.lexists(path):
                problem = (f"“{name}” already exists in {self.where(folder)}. "
                           "Pick another name.")
            elif self.archive_store.reserves(folder, name):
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

    def reset_zoom(self):
        tab = self.current_tab()
        if tab is not None:
            tab.reset_zoom()

    def open_linked(self, path, fragment):
        """Follow a link to another of the open folder's documents, to the
        heading `fragment` names if any. False if it isn't one of them."""
        for tab in self.document_tabs():
            if tab.file_path and (tab.file_path == path or self.same_file(tab.file_path, path)):
                break
        else:
            return False
        self.show_document(tab)
        if fragment and not tab.editing:
            self.later(tab, lambda: self.scroll_to_heading(tab, fragment))
        return True

    @staticmethod
    def scroll_to_heading(tab, fragment):
        if tab.browser is not None and not tab.editing:
            tab.browser.finish_loading()
            # Finishes the layout, so the heading has its real position
            tab.browser.document().documentLayout().documentSize()
            tab.browser.scrollToAnchor(fragment)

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
                version = write_atomic(destination, in_format_of(destination, text),
                                       expected_version=expected)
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
        if is_new:
            # Into its folder in the explorer, among the others
            self.load_docs()
        return True

    def on_dirty_changed(self, tab):
        dirty = tab.is_dirty()
        index = self.tabs.indexOf(tab)
        if index >= 0:
            self.tabs.setTabText(index, tab.title + (" •" if dirty else ""))
        self.explorer.refresh_tab(tab)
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
        self.archive_toggle.apply_colors(self.colors, self.is_dark)
        self.archive_drawer.apply_colors(self.colors, self.is_dark)

    def update_archive_ui(self):
        """Keep the archive button's count and the Archive action in step."""
        self.archive_toggle.set_state(len(self.archive_store),
                                     self.archive_drawer.isVisible())
        tab = self.current_tab()
        can_archive = tab is not None and tab.file_path is not None
        self.archive_btn.setEnabled(can_archive)
        if tab is not None and not can_archive:
            self.archive_btn.setToolTip("Save this document before archiving it")
        else:
            self.archive_btn.setToolTip(
                "Archive this document — it moves to the archive/ folder and "
                f"leaves the explorer. {ARCHIVE_SHORTCUT} archives without asking.")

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

    # --- Explorer ---

    def refresh_explorer(self):
        if self.single_file:
            return
        self._starred = self.saved_stars()
        documents = [(None if tab.file_path is None else self.relpath(tab.file_path), tab)
                     for tab in self.document_tabs()]
        self.explorer.populate(self._folders, documents, self.current_tab())

    def show_document(self, tab):
        """The explorer picked a document: bring it to the front."""
        if self.tabs.indexOf(tab) >= 0:
            self.tabs.setCurrentWidget(tab)

    def toggle_explorer(self):
        if self.single_file or not self.docs_path:
            return
        visible = not self.explorer.isVisible()
        self.explorer.setVisible(visible)
        self.settings.setValue("explorer_visible", visible)

    def focus_explorer(self):
        if self.single_file or not self.docs_path:
            return
        if not self.explorer.isVisible():
            self.toggle_explorer()
        self.explorer.tree.setFocus()

    def filter_explorer(self):
        self.focus_explorer()
        if not self.single_file and self.docs_path:
            self.explorer.focus_filter()

    def save_explorer_width(self, *_):
        if self.explorer.isVisible():
            self.settings.setValue("explorer_width", self.sidebar_split.sizes()[0])

    def save_expanded_folders(self):
        if self.single_file or not self.docs_path:
            return
        self.settings.setValue("explorer_expanded/" + self.settings_key(),
                               sorted(f for f in self.explorer.expanded if isinstance(f, str)))

    def restore_expanded_folders(self):
        if self.single_file or not self.docs_path:
            self.explorer.expanded = set()
            return
        saved = self.settings.value("explorer_expanded/" + self.settings_key(), [])
        if isinstance(saved, str):
            # QSettings hands back a lone value without its list
            saved = [saved]
        self.explorer.expanded = {f for f in saved or [] if isinstance(f, str) and f}

    # --- Stars ---

    def saved_stars(self):
        """The starred documents, relative to the docs folder."""
        if self.single_file or not self.docs_path:
            return set()
        return set(self.settings.value("starred/" + self.settings_key(), [], type=list))

    def save_stars(self, starred):
        self._starred = set(starred)
        key = "starred/" + self.settings_key()
        if starred:
            self.settings.setValue(key, sorted(starred))
        else:
            self.settings.remove(key)

    def is_starred(self, tab):
        return tab.file_path is not None and self.relpath(tab.file_path) in self._starred

    def toggle_star(self, tab):
        """Star a document, or unstar it. One never saved has no file to star."""
        if self.single_file or tab.file_path is None:
            return
        self.save_stars(self.saved_stars() ^ {self.relpath(tab.file_path)})
        self.explorer.refresh_tab(tab)

    def set_stars(self, tabs, starred):
        """Star all of these documents, or unstar them all."""
        rels = {self.relpath(tab.file_path) for tab in tabs}
        self.save_stars(self.saved_stars() | rels if starred else self.saved_stars() - rels)
        for tab in tabs:
            self.explorer.refresh_tab(tab)

    def follow_stars(self, old, new):
        """Keep the stars of a file or folder moved from `old` to `new`."""
        starred = self.saved_stars()
        moved = {new + rel[len(old):] if is_within(rel, old) else rel for rel in starred}
        if moved != starred:
            self.save_stars(moved)

    def settings_key(self):
        """The docs folder as a settings key: QSettings treats "/" as nesting."""
        return self.docs_path.replace("\\", "/").strip("/").replace("/", "|")

    def explorer_hover_text(self, item):
        kind, payload = item.data(0, KIND), item.data(0, PAYLOAD)
        if kind == FOLDER:
            count = sum(1 for tab in self.document_tabs()
                        if tab.file_path and is_within(self.relpath(tab.file_path), payload))
            return f"{payload}\n{count} document{'s' if count != 1 else ''}"
        if payload.file_path is None:
            return f"Not saved yet\nSave it (Ctrl+S), or close it (Ctrl+W)"
        text = payload.hover_text()
        rel = self.relpath(payload.file_path)
        return f"{rel}\n{text}" if text else rel

    def where(self, folder):
        """A folder, relative to the docs folder, as a message names it."""
        return f"the “{folder}” folder" if folder else "the docs folder"

    def show_explorer_menu(self, position):
        tree = self.explorer.tree
        item = tree.itemAt(position)
        menu = ContextMenu(self)
        menu.setToolTipsVisible(True)
        muted = self.is_dark and '#9aa5b1' or '#5d6d7e'
        danger = self.is_dark and '#e06c75' or '#c0392b'
        kind = item.data(0, KIND) if item is not None else None

        several = self.explorer.selected_tabs() if kind == DOCUMENT else []
        if several and item in tree.selectedItems():
            self.add_several_actions(menu, several, item, muted, danger)
        elif kind == DOCUMENT:
            self.add_document_actions(menu, item.data(0, PAYLOAD), item, muted, danger)
        else:
            folder = item.data(0, PAYLOAD) if kind == FOLDER else ""
            new_doc = menu.addAction("New document here" if kind == FOLDER
                                     else "New document\tCtrl+N")
            new_doc.setIcon(svg_icon("file-plus", muted, 15))
            new_doc.triggered.connect(lambda: self.new_document(folder))
            new_folder = menu.addAction("New folder here…" if kind == FOLDER
                                        else "New folder…")
            new_folder.setIcon(svg_icon("folder-plus", muted, 15))
            new_folder.triggered.connect(lambda: self.new_folder(folder))
            menu.addSeparator()
            if kind == FOLDER:
                rename = menu.addAction("Rename folder…\tF2")
                rename.setIcon(svg_icon("edit", muted, 15))
                rename.triggered.connect(lambda: self.rename_folder(folder))
                copy_path = menu.addAction("Copy folder path")
                copy_path.setIcon(svg_icon("copy", muted, 15))
                copy_path.triggered.connect(
                    lambda: self.copy_path(self.folder_path(folder), item, "Folder path copied"))
                menu.addSeparator()
                delete = menu.addAction("Delete folder…\tDel")
                delete.setIcon(svg_icon("discard", danger, 15))
                delete.triggered.connect(lambda: self.delete_folder(folder))
            else:
                collapse = menu.addAction("Collapse all folders")
                collapse.setIcon(svg_icon("minus-square", muted, 15))
                collapse.triggered.connect(self.explorer.collapse_all)
        if item is None:
            # About the whole folder, so not on a row's own menu
            menu.addSeparator()
            browse = menu.addAction(
                ("Hide archived documents" if self.archive_drawer.isVisible()
                 else "Show archived documents") + f"\t{DRAWER_SHORTCUT}")
            browse.setIcon(svg_icon("unarchive", muted, 15))
            browse.triggered.connect(self.toggle_archive)
        index = tree.indexAt(position)
        tree.menu_index = QPersistentModelIndex(index) if index.isValid() else None
        tree.viewport().update()
        menu.exec(tree.viewport().mapToGlobal(position))
        tree.menu_index = None
        tree.viewport().update()

    def add_document_actions(self, menu, tab, item, muted, danger):
        rename = menu.addAction(f"Rename\t{RENAME_SHORTCUT}")
        rename.setIcon(svg_icon("edit", muted, 15))
        rename.triggered.connect(lambda: self.rename_tab(tab))
        if tab.file_path is None:
            close = menu.addAction("Close\tCtrl+W")
            close.setIcon(svg_icon("cancel", muted, 15))
            close.triggered.connect(lambda: self.close_tab(tab))
            return
        starred = self.is_starred(tab)
        star = menu.addAction(f"{'Unstar' if starred else 'Star'}\tTriple-click")
        star.setIcon(svg_icon("star-filled" if starred else "star",
                              self.colors['star'] if starred else muted, 15))
        star.triggered.connect(lambda: self.toggle_star(tab))
        archive = menu.addAction(f"Archive\t{ARCHIVE_SHORTCUT}")
        archive.setIcon(svg_icon("archive", muted, 15))
        archive.triggered.connect(lambda: self.archive_tab(tab))
        copy_path = menu.addAction("Copy file path")
        copy_path.setIcon(svg_icon("copy", muted, 15))
        copy_path.triggered.connect(
            lambda: self.copy_path(tab.file_path, item, "File path copied"))
        menu.addSeparator()
        delete = menu.addAction("Delete…\tDel")
        delete.setIcon(svg_icon("discard", danger, 15))
        delete.triggered.connect(lambda: self.delete_tab(tab))

    def add_several_actions(self, menu, tabs, item, muted, danger):
        """What can be done to all the documents selected in the explorer."""
        count = f"{len(tabs)} documents"
        starred = sum(self.is_starred(tab) for tab in tabs)
        if starred < len(tabs):
            star = menu.addAction(f"Star {count}")
            star.setIcon(svg_icon("star", muted, 15))
            star.triggered.connect(lambda: self.set_stars(tabs, True))
        if starred:
            unstar = menu.addAction(f"Unstar {count}")
            unstar.setIcon(svg_icon("star-filled", self.colors['star'], 15))
            unstar.triggered.connect(lambda: self.set_stars(tabs, False))
        archive = menu.addAction(f"Archive {count}\t{ARCHIVE_SHORTCUT}")
        archive.setIcon(svg_icon("archive", muted, 15))
        archive.triggered.connect(lambda: self.archive_tabs(tabs))
        copy_paths = menu.addAction("Copy file paths")
        copy_paths.setIcon(svg_icon("copy", muted, 15))
        copy_paths.triggered.connect(lambda: self.copy_path(
            self.csv_paths(tabs), item, f"{len(tabs)} file paths copied"))
        menu.addSeparator()
        delete = menu.addAction(f"Delete {count}…\tDel")
        delete.setIcon(svg_icon("discard", danger, 15))
        delete.triggered.connect(lambda: self.delete_tabs(tabs))

    @staticmethod
    def csv_paths(tabs):
        """The documents' full paths as one CSV row, quoted where they need it."""
        row = io.StringIO()
        csv.writer(row, lineterminator="").writerow([tab.file_path for tab in tabs])
        return row.getvalue()

    def copy_path(self, path, item, note):
        QApplication.clipboard().setText(path)
        # Just under the row the menu was opened on, so the note reads as
        # belonging to it
        tree = self.explorer.tree
        rect = tree.visualItemRect(item)
        anchor = tree.viewport().mapTo(self, rect.bottomLeft())
        show_toast(self, note, anchor, below=True)

    def explorer_selection(self):
        item = self.explorer.selected_item()
        if item is None or self.explorer.selected_tabs():
            return None, None
        return item.data(0, KIND), item.data(0, PAYLOAD)

    def delete_explorer_selection(self):
        several = self.explorer.selected_tabs()
        if several:
            self.delete_tabs(several)
            return
        kind, payload = self.explorer_selection()
        if kind == FOLDER:
            self.delete_folder(payload)
        elif kind == DOCUMENT:
            if payload.file_path is None:
                self.close_tab(payload)
            else:
                self.delete_tab(payload)

    def rename_explorer_selection(self):
        kind, payload = self.explorer_selection()
        if kind == FOLDER:
            self.rename_folder(payload)
        elif kind == DOCUMENT:
            self.rename_tab(payload)

    # --- Folders ---

    def folder_name_problem(self, parent, name):
        """Why `name` can't be a new folder in `parent`, or None if it can."""
        if not name:
            return "Give the folder a name."
        if "/" in name or "\\" in name or name in (".", ".."):
            return "A name can't contain slashes."
        if name.startswith("."):
            return "A name can't start with a dot: the folder would be hidden."
        if system_name_problem(name):
            return system_name_problem(name)
        if not parent and name == ARCHIVE_DIRNAME:
            return (f"“{ARCHIVE_DIRNAME}” is where archived documents are kept. "
                    "Pick another name.")
        if os.path.lexists(os.path.join(self.folder_path(parent), name)):
            return f"“{name}” already exists in {self.where(parent)}. Pick another name."
        return None

    def new_folder(self, parent=None):
        """Make a subfolder to group documents in."""
        if self.single_file or not self.docs_path:
            return
        if parent is None:
            parent = self.explorer.current_folder()
        typed, problem = "", None
        while True:
            typed = ask_folder_name(self, typed, self.colors, self.is_dark, problem,
                                    within=parent)
            if typed is None:
                return
            name = typed.strip()
            problem = self.folder_name_problem(parent, name)
            if problem is None:
                break
        rel = f"{parent}/{name}" if parent else name
        try:
            os.mkdir(self.folder_path(rel))
        except OSError as e:
            self.message("Could not make the folder", str(e), ERROR)
            return
        if parent:
            self.explorer.expanded.add(parent)
        self.load_docs()
        self.explorer.select_folder(rel)
        self.explorer.tree.setFocus()

    def rename_folder(self, rel):
        parent, old_name = parent_folder(rel), os.path.basename(rel)
        typed, problem = None, None
        while True:
            typed = ask_folder_name(self, old_name, self.colors, self.is_dark, problem,
                                    rename=True, suggested=typed)
            if typed is None:
                return
            name = typed.strip()
            if name == old_name:
                return
            problem = self.folder_name_problem(parent, name)
            if problem is None:
                break
        new_rel = f"{parent}/{name}" if parent else name
        if self.move_path(self.folder_path(rel), self.folder_path(new_rel),
                          "Could not rename the folder"):
            self.follow_folder(rel, new_rel)
            self.load_docs()
            self.explorer.select_folder(new_rel)

    def follow_folder(self, old, new):
        """Keep the folders that were open, open, under a folder's new path."""
        self.explorer.expanded = {
            new + f[len(old):] if is_within(f, old) else f for f in self.explorer.expanded}
        self.save_expanded_folders()

    def delete_folder(self, rel):
        """Move a folder and everything in it to the trash, after asking."""
        path = self.folder_path(rel)
        inside = [tab for tab in self.document_tabs()
                  if tab.file_path and is_within(self.relpath(tab.file_path), rel)]
        dirty = any(tab.is_dirty() for tab in inside)
        if not ask_delete_folder(self, os.path.basename(rel), len(inside),
                                 self.colors, self.is_dark, dirty):
            return
        released = self.watcher.release(path) if WINDOWS else []
        moved, _ = QFile.moveToTrash(path)
        if not moved:
            self.watcher.resume(released)
            self.message("Could not delete",
                         f"Could not move the folder to the trash:\n{path}", ERROR)
            return
        for tab in inside:
            # The edits go with the files: left dirty, the tabs would offer to
            # save them as they close, and saving would bring the files back
            if tab.is_dirty():
                tab.revert()
            self.settings.remove(zoom_key(tab.file_path))
            self._encoding_prompted.pop(tab.file_path, None)
        self.save_stars(self.saved_stars() - {self.relpath(tab.file_path) for tab in inside})
        self.load_docs()

    def move_item(self, kind, payload, target, before=None):
        """Move a document or a folder into the folder `target`, as a drag asks.

        A document goes in front of the document `before` there, relative to
        the docs folder, or with None to the end of the folder.
        """
        if kind == DOCUMENT:
            if payload.file_path is None:
                return
            source, name = payload.file_path, os.path.basename(payload.file_path)
            title = payload.title
        else:
            source, name = self.folder_path(payload), os.path.basename(payload)
            title = name
        destination = os.path.join(self.folder_path(target), name)
        if os.path.lexists(destination):
            self.message("Could not move",
                         f"{self.where(target)[0].upper()}{self.where(target)[1:]} "
                         f"already has a “{name}”. Rename one of them first.")
            return
        if kind == DOCUMENT and self.archive_store.reserves(target, name):
            self.message("Could not move", self.archived_name_problem(name))
            return
        if kind == FOLDER and not target and name == ARCHIVE_DIRNAME:
            self.message("Could not move",
                         f"“{ARCHIVE_DIRNAME}” at the top of the docs folder is "
                         "where archived documents are kept. Rename this folder first.")
            return
        if not self.move_path(source, destination, f"Could not move “{title}”"):
            return
        new_rel = f"{target}/{name}" if target else name
        if kind == FOLDER:
            self.follow_folder(payload, new_rel)
        else:
            self.place_document(new_rel, before)
        if target:
            # Show where it went
            self.explorer.expanded.add(target)
            self.save_expanded_folders()
        self.load_docs()
        if kind == FOLDER:
            self.explorer.select_folder(new_rel)

    def move_documents(self, tabs, target, before=None, placed=False):
        """Move several documents into the folder `target` together.

        `placed` puts them all, in this order, in front of the document
        `before`, or at the end with None. Otherwise those in the folder
        already stay where they are, and the others go to the end. One that
        can't be moved stays, and is reported once the rest have.
        """
        before_rel = self.relpath(before.file_path) if before is not None else None
        problems = []
        for tab in tabs:
            name = os.path.basename(tab.file_path)
            rel = f"{target}/{name}" if target else name
            if self.tab_folder(tab) != target:
                where = self.where(target)
                if os.path.lexists(self.abs_path(rel)):
                    problems.append(f"{where[0].upper()}{where[1:]} already has a “{name}”.")
                    continue
                if self.archive_store.reserves(target, name):
                    problems.append(self.archived_name_problem(name))
                    continue
                if not self.move_path(tab.file_path, self.abs_path(rel),
                                      f"Could not move “{tab.title}”"):
                    continue
            elif not placed:
                continue
            self.place_document(rel, before_rel)
        if target:
            self.explorer.expanded.add(target)
            self.save_expanded_folders()
        self.load_docs()
        self.explorer.select_tabs(tabs)
        if problems:
            self.message(f"Could not move {len(problems)} of {len(tabs)} documents",
                         "\n\n".join(problems))

    def move_path(self, old, new, failure):
        """Rename a file or folder, carrying its open documents along.

        Documents keep their unsaved edits, zoom and place; only the path
        they save to changes. False if the move failed (and was reported).
        """
        moving = [tab for tab in self.document_tabs()
                  if tab.file_path and (tab.file_path == old
                                        or tab.file_path.startswith(old + os.sep))]
        before = {}
        for tab in moving:
            try:
                before[tab] = disk_version(tab.file_path)
            except OSError:
                before[tab] = None
        released = self.watcher.release(old) if WINDOWS and os.path.isdir(old) else []
        try:
            os.rename(old, new)
        except OSError as e:
            self.watcher.resume(released)
            self.message(failure, str(e), ERROR)
            return False
        if not self.single_file:
            self.follow_document_order(self.relpath(old), self.relpath(new))
            self.follow_stars(self.relpath(old), self.relpath(new))
            self.follow_new_documents(self.relpath(old), self.relpath(new))

        for tab in moving:
            old_path = tab.file_path
            new_path = new + old_path[len(old):]
            version = before[tab]
            if version is not None and tab.editor_version == version:
                # Moving updates ctime. Keep a previously current editor current.
                try:
                    after = disk_version(new_path)
                except OSError:
                    after = None
                if after is not None and version[:-1] == after[:-1]:
                    tab.editor_version = after
            carry_zoom(self.settings, old_path, new_path)
            tab.file_path = new_path
            if tab.browser is not None:
                tab.browser.file_path = new_path
            if old_path in self._encoding_prompted:
                self._encoding_prompted[new_path] = self._encoding_prompted.pop(old_path)
        current = self.current_tab()
        if current in moving:
            # Reopen on it, at its new path
            self.save_last_tab(self.tabs.indexOf(current))
        return True

    def follow_new_documents(self, old, new):
        """Never-saved documents stay with their folder when it moves."""
        for tab in self.document_tabs():
            folder = getattr(tab, "save_folder", "")
            if tab.file_path is None and (folder == old or folder.startswith(old + "/")):
                tab.save_folder = new + folder[len(old):]

    # --- Rename ---

    def rename_current(self):
        tab = self.current_tab()
        if tab is not None and not self.single_file:
            self.rename_tab(tab)

    def rename_tab(self, tab):
        """Rename a document's file, in the folder it is in.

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
            # The explorer lists *.md, so that is the extension it keeps
            if title.lower().endswith(".md"):
                title = title[:-3].rstrip()
            name = title + ".md"
            if title == tab.title:
                return
            if not title:
                problem = "Give the document a name."
            elif "/" in title or "\\" in title or title in (".", ".."):
                problem = "A name can't contain slashes."
            elif system_name_problem(name):
                problem = system_name_problem(name)
            elif tab.file_path is None:
                if any(t.title == title for t in self.document_tabs() if t is not tab):
                    problem = f"Another unsaved document is already called “{title}”."
                else:
                    break
            else:
                folder = self.tab_folder(tab)
                new_path = os.path.join(os.path.dirname(tab.file_path), name)
                if os.path.exists(new_path) and not self.same_file(new_path, tab.file_path):
                    problem = (f"“{name}” already exists in {self.where(folder)}. "
                               "Pick another name.")
                elif self.archive_store.reserves(folder, name):
                    problem = self.archived_name_problem(name)
                else:
                    break

        if tab.file_path is None:
            tab.title = title
            self.on_dirty_changed(tab)
            return

        if not self.move_path(tab.file_path, new_path, "Could not rename the file"):
            return
        tab.title = title
        self.on_dirty_changed(tab)
        # Re-arm the watcher on the new path, and re-sort the explorer
        self.load_docs()

    @staticmethod
    def archived_name_problem(name):
        # Taking it would leave the archived one nowhere to come back to
        return (f"An archived document called “{name}” comes back here when it "
                "is unarchived. Pick another name, or unarchive or delete that one first.")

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
        several = self.explorer.selected_tabs()
        if several and not confirm and self.explorer.tree.hasFocus():
            # The shortcut, pressed on a selection
            self.archive_tabs(several)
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
        """Move a document into the archive folder, out of the explorer."""
        if tab.file_path is None:
            return
        # The tab is about to disappear, so settle its edits first
        if not self.confirm_discarding_edits([tab]):
            return
        name = os.path.basename(tab.file_path)
        try:
            self.archive_store.archive(self.relpath(tab.file_path))
        except ArchiveError as e:
            self.message("Could not archive", str(e), ERROR)
            return
        carry_zoom(self.settings, tab.file_path, self.archive_store.file_path(name))
        self.load_docs()
        if self.archive_drawer.isVisible():
            # Show what was just put away, so archiving is never a blind action
            self.archive_drawer.rebuild(select=name)

    def archive_tabs(self, tabs):
        """Archive several documents. One that can't be stays where it is."""
        if not self.confirm_discarding_edits(tabs):
            return
        name, problems = None, []
        for tab in tabs:
            try:
                self.archive_store.archive(self.relpath(tab.file_path))
                name = os.path.basename(tab.file_path)
                carry_zoom(self.settings, tab.file_path,
                           self.archive_store.file_path(name))
            except ArchiveError as e:
                problems.append(str(e))
        self.load_docs()
        if name is not None and self.archive_drawer.isVisible():
            self.archive_drawer.rebuild(select=name)
        if problems:
            self.message(f"Could not archive {len(problems)} of {len(tabs)} documents",
                         "\n\n".join(problems), ERROR)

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

    def delete_tabs(self, tabs):
        """Move several documents' files to the trash, after asking once."""
        if not ask_delete_several(self, [tab.title for tab in tabs], self.colors,
                                  self.is_dark, dirty=any(tab.is_dirty() for tab in tabs)):
            return
        failed = []
        for tab in tabs:
            path = tab.file_path
            if not self.move_to_trash(path):
                failed.append(path)
            elif tab.is_dirty():
                # As in delete_tab: its edits go with the file
                tab.revert()
        self.load_docs()
        if failed:
            self.message("Could not delete", "Could not move these files to the trash:\n"
                         + "\n".join(failed), ERROR)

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
        if not self.move_to_trash(path):
            self.message("Could not delete",
                         f"Could not move the file to the trash:\n{path}", ERROR)
            return False
        # Closes the tab, prunes the archive and refreshes the drawer
        self.load_docs()
        return True

    def move_to_trash(self, path):
        """Trash a document's file and forget what was kept about it. The
        caller lists the folder again. False if it could not be moved."""
        moved, _ = QFile.moveToTrash(path)
        if not moved:
            return False
        name = os.path.basename(path)
        self.settings.remove(zoom_key(path))
        self._encoding_prompted.pop(path, None)
        rel = self.relpath(path)
        if self.same_file(os.path.dirname(path), self.archive_store.folder):
            # An archived document's star waits at the place it came from
            origin = self.archive_store.origin(name)
            rel = f"{origin}/{name}" if origin else name
            self.archive_store.forget(name)
        self.save_stars(self.saved_stars() - {rel})
        return True

    def on_unarchived(self, relpath):
        """A document came back out of the drawer; bring it to the front."""
        if parent_folder(relpath):
            self.explorer.expanded.add(parent_folder(relpath))
        path = self.abs_path(relpath)
        archived = self.archive_store.file_path(relpath)
        # Without one, a zoom from before archiving carried it still stands
        if self.settings.contains(zoom_key(archived)):
            carry_zoom(self.settings, archived, path)
        self.load_docs()
        for tab in self.document_tabs():
            if tab.file_path == path:
                self.tabs.setCurrentWidget(tab)
                break

    def closeEvent(self, event):
        if self.confirm_discarding_edits():
            self.save_window_size()
            event.accept()
        else:
            event.ignore()

    def add_tab(self, title, file_path):
        # Create the tab without rendering; content is converted lazily
        # the first time the tab is shown (see render_tab)
        tab = DocumentTab(file_path, title, self.is_dark, colors=self.colors, settings=self.settings)
        tab.open_document = self.open_linked
        tab.preview_ready.connect(self.on_preview_ready)
        tab.dirty_changed.connect(lambda: self.on_dirty_changed(tab))
        if file_path is None:
            tab.set_editing(True)
        return self.tabs.addTab(tab, title)

    def release_old_views(self, tab):
        """Note `tab` as the one viewed last, and free the pages of those
        viewed longest ago."""
        self._viewed = [t for t in self._viewed
                        if t is not tab and not sip.isdeleted(t) and t.browser is not None]
        self._viewed.append(tab)
        for old in self._viewed[:-MAX_VIEWS]:
            old.release_browser()

    def restore_kept_scroll(self, tab, browser):
        """Scroll a page rendered again after release_old_views to where it was."""
        scroll, tab.kept_scroll = tab.kept_scroll, 0

        def restore():
            # Unless it has been scrolled since
            if tab.browser is browser and not browser.verticalScrollBar().value():
                browser.document().documentLayout().documentSize()
                browser.verticalScrollBar().setValue(scroll)

        if browser.loading:
            browser.preview_ready.connect(restore, Qt.ConnectionType.SingleShotConnection)
        else:
            self.later(tab, restore)

    def render_tab(self, index, preserve_scroll=False):
        tab = self.tabs.widget(index)
        if not isinstance(tab, DocumentTab):
            return
        self.release_old_views(tab)
        if tab.rendered or tab.editing:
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
        if tab.kept_scroll:
            self.restore_kept_scroll(tab, browser)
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
        return self.get_html_style(), self.colors['code_text'], self.is_dark

    def get_html_style(self):
        if self._html_style is None:
            self._html_style = markdown_css(self.colors, self.is_dark)
        return self._html_style

