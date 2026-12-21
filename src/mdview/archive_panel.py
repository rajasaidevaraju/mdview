"""The archive's own corner of the window: a status strip and a drawer.

Archiving is a toolbar action, so browsing the archive deliberately is not a
button: a strip along the bottom edge reports how many documents are put away
and opens a drawer that lists them next to their rendered contents.
"""

import os
from datetime import datetime

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut, QTextCursor
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget,
                             QListWidgetItem, QPushButton,
                             QSplitter, QToolButton, QVBoxLayout, QWidget)

from .browser import MarkdownBrowser
from .context_menu import ContextMenu
from .archive import ArchiveError
from .dialogs import ERROR, show_message
from .icons import svg_icon, svg_pixmap
from .shortcuts import ARCHIVE_SHORTCUT, DRAWER_SHORTCUT
from .styles import ghost_button_style, table_border_color
from .textfiles import NotUtf8Error, read_text



def display_title(filename):
    return filename[:-3] if filename.lower().endswith(".md") else filename


def format_archived_at(value):
    """Turn a stored timestamp into something readable, unparsed if need be."""
    if not value:
        return "Archived"
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return f"Archived {value}"
    return f"Archived {moment.strftime('%d %b %Y at %H:%M')}"


class ArchiveStrip(QFrame):
    """The bottom edge: a count of what is archived, clickable to open it."""

    clicked = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setObjectName("archiveStrip")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 5, 12, 5)
        layout.setSpacing(8)

        self.icon = QLabel()
        layout.addWidget(self.icon)
        self.label = QLabel()
        layout.addWidget(self.label)
        layout.addStretch()
        self.hint = QLabel()
        self.hint.setObjectName("archiveStripHint")
        layout.addWidget(self.hint)

        self._count = 0
        self._open = False

    def apply_colors(self, colors, is_dark):
        self.colors = colors
        self.icon.setPixmap(svg_pixmap("archive", colors['text_main'], 14,
                                       self.devicePixelRatioF()))
        self.refresh()

    def set_state(self, count, is_open):
        self._count = count
        self._open = is_open
        self.refresh()

    def refresh(self):
        if self._count:
            self.label.setText(f"{self._count} archived document"
                               f"{'s' if self._count != 1 else ''}")
        else:
            self.label.setText("Nothing archived")
        self.hint.setText(("Hide archive" if self._open else "Show archive")
                          + f"  ·  {DRAWER_SHORTCUT}")
        self.setToolTip(f"{'Hide' if self._open else 'Show'} the archived "
                        f"documents ({DRAWER_SHORTCUT})")

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class ArchiveDrawer(QWidget):
    """Archived documents on the left, the selected one's contents on the right.

    Rendering is the window's job — it owns the markdown converter and the
    theme — so the drawer asks for HTML through `render_html`.
    """

    # The document's path, relative to the docs folder, now it is back
    unarchived = pyqtSignal(str)
    # The window confirms and does the deleting: it also owns the open tabs
    delete_requested = pyqtSignal(str)
    closed = pyqtSignal()

    def __init__(self, store, render_html, *, settings=None):
        super().__init__()
        self.setObjectName("archiveDrawer")
        self.store = store
        self.render_html = render_html
        self.colors = None
        self.is_dark = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("archiveHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(12, 8, 8, 8)
        header_layout.setSpacing(10)

        self.header_icon = QLabel()
        header_layout.addWidget(self.header_icon)
        self.heading = QLabel("Archive")
        self.heading.setObjectName("archiveHeading")
        header_layout.addWidget(self.heading)
        header_layout.addStretch()

        self.subtitle = QLabel()
        self.subtitle.setObjectName("archiveSubtitle")
        header_layout.addWidget(self.subtitle)

        self.unarchive_btn = QPushButton(" Unarchive")
        self.unarchive_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.unarchive_btn.clicked.connect(self.unarchive_selected)
        header_layout.addWidget(self.unarchive_btn)

        self.delete_btn = QPushButton(" Delete")
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.clicked.connect(self.delete_selected)
        header_layout.addWidget(self.delete_btn)

        self.close_btn = QToolButton()
        self.close_btn.setAutoRaise(True)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setToolTip(f"Hide the archive ({DRAWER_SHORTCUT})")
        self.close_btn.clicked.connect(self.closed.emit)
        header_layout.addWidget(self.close_btn)
        layout.addWidget(header)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        self.list = QListWidget()
        self.list.setObjectName("archiveList")
        self.list.setCursor(Qt.CursorShape.PointingHandCursor)
        self.list.currentItemChanged.connect(lambda *_: self.show_selected())
        # Not itemActivated: on desktops set to single-click activation (KDE's
        # default) that fires on the click meant to preview an entry
        self.list.itemDoubleClicked.connect(
            lambda item: self.unarchive(item.data(Qt.ItemDataRole.UserRole)))
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            QShortcut(QKeySequence(key), self.list, self.unarchive_selected,
                      context=Qt.ShortcutContext.WidgetShortcut)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.list, self.delete_selected,
                  context=Qt.ShortcutContext.WidgetShortcut)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.show_list_menu)
        self.splitter.addWidget(self.list)

        # A MarkdownBrowser so archived documents keep click-to-copy too
        self.preview = MarkdownBrowser(settings=settings)
        self.preview.setObjectName("archivePreview")
        self.preview.verticalScrollBar().setCursor(Qt.CursorShape.PointingHandCursor)
        self.splitter.addWidget(self.preview)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([230, 620])
        layout.addWidget(self.splitter, 1)

    # --- Theming ---

    def apply_colors(self, colors, is_dark):
        self.colors = colors
        self.is_dark = is_dark
        self.preview.apply_hover_colors(colors['accent'])
        self.preview.apply_marker_color(colors['accent'], colors['text_muted'])
        self.preview.apply_heading_colors(colors['table_border'], colors['table_border'])
        self.preview.apply_code_colors(colors['pre_border'], colors['text_muted'])
        self.preview.apply_table_colors(colors['html_bg'], table_border_color(is_dark))
        ratio = self.devicePixelRatioF()
        self.header_icon.setPixmap(svg_pixmap("archive", colors['accent'], 17, ratio))
        self.close_btn.setIcon(svg_icon("cancel", colors['text_main'], 15))
        color = is_dark and '#4ec98a' or '#1e8449'
        self.unarchive_btn.setIcon(svg_icon("unarchive", color))
        self.unarchive_btn.setStyleSheet(ghost_button_style(
            color, colors['btn_bg'], colors['btn_hover'], colors['text_disabled']))
        danger = self.danger_color()
        self.delete_btn.setIcon(svg_icon("discard", danger))
        self.delete_btn.setStyleSheet(ghost_button_style(
            danger, colors['btn_bg'], colors['btn_hover'], colors['text_disabled']))
        self.show_selected()

    def danger_color(self):
        return self.is_dark and '#e06c75' or '#c0392b'

    # --- Contents ---

    def rebuild(self, select=None):
        """Reload the list, keeping the selection where it can be kept."""
        keep = select or self.selected_name()
        self.list.blockSignals(True)
        self.list.clear()
        for entry in self.store.entries():
            item = QListWidgetItem(display_title(entry["file"]))
            item.setData(Qt.ItemDataRole.UserRole, entry["file"])
            item.setToolTip(f"{entry['file']}\n{format_archived_at(entry['archived_at'])}"
                            "\nDouble-click to unarchive")
            self.list.addItem(item)
            if entry["file"] == keep:
                self.list.setCurrentItem(item)
        if self.list.count() and self.list.currentRow() < 0:
            self.list.setCurrentRow(0)
        self.list.blockSignals(False)

        count = len(self.store)
        self.heading.setText(f"Archive · {count} document{'s' if count != 1 else ''}"
                             if count else "Archive · empty")
        self.show_selected()

    def selected_name(self):
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def show_selected(self):
        # Nothing to show while hidden: opening the drawer rebuilds it, and
        # skipping this keeps Markdown off the startup path
        if self.colors is None or not self.isVisible():
            return
        name = self.selected_name()
        self.unarchive_btn.setEnabled(name is not None)
        self.unarchive_btn.setToolTip(
            f"Bring “{display_title(name)}” back into the explorer" if name
            else "Select an archived document first")
        self.delete_btn.setEnabled(name is not None)
        self.delete_btn.setToolTip(
            f"Move “{display_title(name)}” to the trash (Delete)" if name
            else "Select an archived document first")
        if name is None:
            self.subtitle.clear()
            self.preview.file_path = None
            self.preview.setHtml(self.placeholder())
            return

        path = self.store.file_path(name)
        try:
            text = read_text(path)
        except NotUtf8Error:
            text = ("# Only UTF-8 files can be opened\n\n"
                    f"`{name}` is in another encoding. Unarchive it and open "
                    "its tab to convert it to UTF-8.")
        except OSError as e:
            text = f"# Could not read this document\n\n`{path}`\n\n`{e}`"
        entry = next((e for e in self.store.entries() if e["file"] == name), None)
        stamp = format_archived_at(entry["archived_at"]) if entry else "Archived"
        origin = self.store.origin(name)
        source = f"  ·  from {origin}/" if origin else ""
        self.subtitle.setText(f"archive/{name}{source}  ·  {stamp}")
        # Lets relative links and images resolve as they do in a tab
        self.preview.file_path = path
        self.preview.setHtml(self.render_html(text))
        # Rewind by the cursor, not the scrollbar: the bar's range is only
        # settled once the document has laid itself out
        self.preview.moveCursor(QTextCursor.MoveOperation.Start)

    def placeholder(self):
        message = ("Nothing is archived. Archive the document you are reading "
                   f"with {ARCHIVE_SHORTCUT}, the toolbar's Archive button, or "
                   "a tab's right-click menu.") if not len(self.store) else \
                  "Pick an archived document on the left to read it."
        return self.render_html(f"*{message}*")

    # --- Actions ---

    def unarchive_selected(self):
        name = self.selected_name()
        if name is not None:
            self.unarchive(name)

    def delete_selected(self):
        name = self.selected_name()
        if name is not None:
            self.delete_requested.emit(name)

    def show_list_menu(self, position):
        item = self.list.itemAt(position)
        if item is None:
            return
        self.list.setCurrentItem(item)
        name = item.data(Qt.ItemDataRole.UserRole)
        title = display_title(name)
        menu = ContextMenu(self)
        muted = self.is_dark and '#9aa5b1' or '#5d6d7e'
        restore = menu.addAction(f"Unarchive “{title}”")
        restore.setIcon(svg_icon("unarchive", muted, 15))
        restore.triggered.connect(lambda: self.unarchive(name))
        menu.addSeparator()
        delete = menu.addAction(f"Delete “{title}”…\tDel")
        delete.setIcon(svg_icon("discard", self.danger_color(), 15))
        delete.triggered.connect(lambda: self.delete_requested.emit(name))
        menu.exec(self.list.viewport().mapToGlobal(position))

    def unarchive(self, name):
        row = self.list.currentRow()
        if self.store.is_archived(name):
            try:
                relpath = self.store.unarchive(name)
            except ArchiveError as e:
                show_message(self, "Could not unarchive", str(e),
                             self.colors, self.is_dark, ERROR)
                return
            self.unarchived.emit(relpath)
        # Land on the neighbour so the drawer stays usable for a run of restores
        remaining = [e["file"] for e in self.store.entries()]
        follow = remaining[min(row, len(remaining) - 1)] if remaining else None
        self.rebuild(select=follow)
