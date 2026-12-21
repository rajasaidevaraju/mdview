"""Every keyboard shortcut, and the panel that lists them.

The list is the single source: the window registers its shortcuts from it, so
the panel can never advertise a key that does nothing or miss one that works.
"""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout, QWidget)

from .fonts import mono_stack
from .icons import svg_icon, svg_pixmap
from .styles import primary_button_style

ARCHIVE_SHORTCUT = "Ctrl+Shift+A"
COPY_FOLDER_SHORTCUT = "Ctrl+Shift+C"
DRAWER_SHORTCUT = "Ctrl+Shift+B"
EXPLORER_SHORTCUT = "Ctrl+B"
EXPLORER_FOCUS_SHORTCUT = "Ctrl+Shift+E"
RENAME_SHORTCUT = "Ctrl+R"
TAB_NUMBER_KEYS = "Ctrl+1–9"
SHORTCUTS_SHORTCUT = "Ctrl+/"

# (group, keys, what it does, window action)
#
# `keys` holds alternatives; each is a key sequence such as "Ctrl+Shift+A".
# `action` is the window attribute path the shortcut runs, or None for keys
# handled where they are typed (the editor, the find box, the archive list).
SHORTCUTS = [
    ("Documents", ("Ctrl+N",), "New document", "new_document"),
    ("Documents", ("Ctrl+E",), "Edit, or back to the rendered view", "toggle_edit_mode"),
    ("Documents", ("Ctrl+S",), "Save (while editing)", "save_current_file"),
    ("Documents", (RENAME_SHORTCUT,), "Rename this document", "rename_current"),
    ("Documents", (TAB_NUMBER_KEYS,), "Go to document 1 to 9", None),
    ("Documents", ("Ctrl+W",), "Close an unsaved document", "close_current_tab"),

    ("Explorer", (EXPLORER_SHORTCUT,), "Show or hide the explorer", "toggle_explorer"),
    ("Explorer", (EXPLORER_FOCUS_SHORTCUT,), "Go to the explorer", "focus_explorer"),
    ("Explorer", ("F2",), "Rename the selected file or folder (in the explorer)", None),
    ("Explorer", ("Del",), "Delete the selected file or folder (in the explorer)", None),

    ("Editing", ("Tab",), "Indent the selected lines", None),
    ("Editing", ("Shift+Tab",), "Unindent the selected lines", None),
    ("Editing", ("`", "*", "_", "~", '"', "'", "(", "[", "{"),
     "With text selected: wrap it", None),

    ("Find", ("Ctrl+F",), "Find in document", "search_bar.show_bar"),
    ("Find", ("F3",), "Next match", "search_bar.find_next"),
    ("Find", ("Shift+F3",), "Previous match", "search_bar.find_prev"),
    ("Find", ("Esc",), "Close the find bar", "search_bar.hide_bar"),

    ("Archive", (ARCHIVE_SHORTCUT,), "Archive this document", "archive_current"),
    ("Archive", (DRAWER_SHORTCUT,), "Show or hide the archive", "toggle_archive"),
    ("Archive", ("Enter",), "Unarchive the selected document (in the list)", None),

    # Ctrl+= is the same key as Ctrl++ without Shift on most layouts
    ("View", ("Ctrl++", "Ctrl+="), "Zoom in", "zoom_in"),
    ("View", ("Ctrl+-",), "Zoom out", "zoom_out"),

    ("App", (COPY_FOLDER_SHORTCUT,), "Copy the docs folder path", "copy_folder_path"),
    ("App", (SHORTCUTS_SHORTCUT,), "Keyboard shortcuts", "show_shortcuts"),
    ("App", ("Ctrl+Q",), "Quit", "close"),
]

# Where each group sits in the panel's two columns
COLUMNS = (("Documents", "Explorer", "App"), ("Editing", "Find", "View", "Archive"))


# Shortcuts that work before a docs folder has been chosen
NO_FOLDER_ACTIONS = ("show_shortcuts", "close")


def register_shortcuts(window):
    """Bind every shortcut that has a window action.

    Returns the shortcuts that act on documents, so the window can switch
    them off while no docs folder is open.
    """
    document_shortcuts = []
    for _, keys, _, action in SHORTCUTS:
        if action is None:
            continue
        target = window
        for part in action.split("."):
            target = getattr(target, part)
        for key in keys:
            shortcut = QShortcut(QKeySequence(key), window, target)
            if action not in NO_FOLDER_ACTIONS:
                document_shortcuts.append(shortcut)
    for number in range(1, 10):
        document_shortcuts.append(QShortcut(
            QKeySequence(f"Ctrl+{number}"), window,
            lambda n=number: window.select_tab(n)))
    return document_shortcuts


def _keycaps(sequence, colors):
    """One key sequence drawn as caps: Ctrl+Shift+A becomes three."""
    row = QHBoxLayout()
    row.setSpacing(3)
    # A "+" key ("Ctrl++") would split into nothing, so peel it off first
    if sequence.endswith("++"):
        keys = sequence[:-2].split("+") + ["+"]
    else:
        keys = sequence.split("+")
    for key in keys:
        cap = QLabel(key)
        cap.setStyleSheet(
            f"QLabel {{ background-color: {colors['btn_bg']}; color: {colors['text_main']};"
            f" border: 1px solid {colors['border']}; border-bottom-width: 2px;"
            f" border-radius: 5px; padding: 1px 7px; font-family: {mono_stack()};"
            f" font-size: 12px; }}")
        row.addWidget(cap)
    return row


class ShortcutsDialog(QDialog):
    """Every shortcut, grouped, with its keys drawn as keycaps."""

    def __init__(self, parent, colors, is_dark):
        super().__init__(parent)
        self.setWindowTitle("Keyboard shortcuts")
        self.setModal(True)
        muted = colors['text_muted']

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(18)

        header = QHBoxLayout()
        header.setSpacing(12)
        icon = QLabel()
        icon.setPixmap(svg_pixmap("keyboard", colors['accent'], 26, self.devicePixelRatioF()))
        header.addWidget(icon)
        title = QLabel("Keyboard shortcuts")
        title.setStyleSheet(f"color: {colors['heading']}; font-size: 16px; font-weight: bold;")
        header.addWidget(title)
        header.addStretch()
        layout.addLayout(header)

        columns = QHBoxLayout()
        columns.setSpacing(36)
        for groups in COLUMNS:
            column = QVBoxLayout()
            column.setSpacing(18)
            for group in groups:
                column.addWidget(self._group(group, colors, muted))
            column.addStretch()
            columns.addLayout(column)
        layout.addLayout(columns)

        footer = QHBoxLayout()
        hint = QLabel(f"Press {SHORTCUTS_SHORTCUT} any time to open this list")
        hint.setStyleSheet(f"color: {muted}; font-size: 11px;")
        footer.addWidget(hint)
        footer.addStretch()
        close = QPushButton(" Close")
        close.setIcon(svg_icon("check", "#ffffff"))
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setStyleSheet(primary_button_style(colors, is_dark))
        close.setDefault(True)
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        layout.addLayout(footer)

        # The window's own Ctrl+/ can't reach a modal dialog, so it closes here
        QShortcut(QKeySequence(SHORTCUTS_SHORTCUT), self, self.accept)
        self.setStyleSheet(f"QDialog {{ background-color: {colors['bg_tab_pane']}; }}")

    @staticmethod
    def _group(name, colors, muted):
        box = QWidget()
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(8)
        heading = QLabel(name.upper())
        heading.setStyleSheet(f"color: {muted}; font-size: 11px; font-weight: bold;")
        grid.addWidget(heading, 0, 0, 1, 2)
        row = 1
        for group, keys, description, _ in SHORTCUTS:
            if group != name:
                continue
            label = QLabel(description)
            label.setStyleSheet(f"color: {colors['text_main']}; font-size: 13px;")
            grid.addWidget(label, row, 0)
            caps = QHBoxLayout()
            caps.setSpacing(6)
            caps.addStretch()
            for sequence in keys:
                caps.addLayout(_keycaps(sequence, colors))
            grid.addLayout(caps, row, 1)
            row += 1
        grid.setColumnStretch(0, 1)
        return box


def show_shortcuts(parent, colors, is_dark):
    ShortcutsDialog(parent, colors, is_dark).exec()
