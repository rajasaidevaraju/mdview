"""Themed dialogs, drawn with the app's own palette and SVG icons."""

import os

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout)

from .icons import svg_icon, svg_pixmap
from .styles import ghost_button_style

SAVE = "save"
DISCARD = "discard"
CANCEL = "cancel"


class SaveChangesDialog(QDialog):
    """Asks what to do about a document with unsaved edits."""

    def __init__(self, parent, title, colors, is_dark):
        super().__init__(parent)
        self.setWindowTitle("Unsaved changes")
        self.setModal(True)
        # Wide enough that the window manager can draw the whole title next to
        # its buttons instead of eliding it
        self.setMinimumWidth(460)
        self.choice = CANCEL

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(18)

        message_row = QHBoxLayout()
        message_row.setSpacing(16)
        icon = QLabel()
        ratio = self.devicePixelRatioF()
        icon.setPixmap(svg_pixmap("alert", colors['accent'], 34, ratio))
        icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        message_row.addWidget(icon)

        text = QLabel(f"<b>“{title}” has unsaved changes.</b>"
                      "<br><span style='opacity: 0.8;'>Save them before closing?</span>")
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setWordWrap(True)
        text.setStyleSheet(f"color: {colors['text_main']}; font-size: 14px;")
        message_row.addWidget(text, 1)
        layout.addLayout(message_row)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch()
        muted = is_dark and '#b0b0b0' or '#5d6d7e'
        danger = is_dark and '#e06c75' or '#c0392b'
        for label, icon_name, result, color in (
                ("Cancel", "cancel", CANCEL, muted),
                ("Discard", "discard", DISCARD, danger),
                ("Save", "save", SAVE, colors['accent'])):
            button = QPushButton(f" {label}")
            button.setIcon(svg_icon(icon_name, color))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(ghost_button_style(
                color, colors['btn_bg'], colors['btn_hover']))
            button.setDefault(result == SAVE)
            button.clicked.connect(lambda _, r=result: self.finish(r))
            buttons.addWidget(button)
        layout.addLayout(buttons)

        self.setStyleSheet(f"QDialog {{ background-color: {colors['bg_tab_pane']}; }}")

    def finish(self, result):
        self.choice = result
        self.accept()


def ask_save_changes(parent, title, colors, is_dark):
    """Returns SAVE, DISCARD or CANCEL."""
    dialog = SaveChangesDialog(parent, title, colors, is_dark)
    dialog.exec()
    return dialog.choice


class ConfirmArchiveDialog(QDialog):
    """Confirms archiving, and teaches the shortcut that skips this dialog."""

    def __init__(self, parent, title, file_path, colors, is_dark,
                 archive_shortcut, drawer_shortcut):
        super().__init__(parent)
        self.setWindowTitle("Archive document")
        self.setModal(True)
        self.setMinimumWidth(470)
        self.confirmed = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(18)

        message_row = QHBoxLayout()
        message_row.setSpacing(16)
        icon = QLabel()
        icon.setPixmap(svg_pixmap("archive", colors['accent'], 34,
                                  self.devicePixelRatioF()))
        icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        message_row.addWidget(icon)

        text = QLabel(
            f"<b>Archive “{title}”?</b><br><span style='opacity: 0.8;'>"
            f"It leaves the tab bar. Nothing is deleted — "
            f"<code>{os.path.basename(file_path)}</code> stays in the docs "
            f"folder, and you can read it or bring it back from the archive "
            f"({drawer_shortcut}).</span>")
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setWordWrap(True)
        text.setStyleSheet(f"color: {colors['text_main']}; font-size: 14px;")
        message_row.addWidget(text, 1)
        layout.addLayout(message_row)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        hint = QLabel(f"{archive_shortcut} archives without asking")
        hint.setStyleSheet(
            f"color: {is_dark and '#9a9a9a' or '#6c757d'}; font-size: 11px;")
        buttons.addWidget(hint)
        buttons.addStretch()

        muted = is_dark and '#b0b0b0' or '#5d6d7e'
        cancel = QPushButton(" Cancel")
        cancel.setIcon(svg_icon("cancel", muted))
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.setStyleSheet(ghost_button_style(
            muted, colors['btn_bg'], colors['btn_hover']))
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)

        confirm = QPushButton(" Archive")
        confirm.setIcon(svg_icon("archive", colors['accent']))
        confirm.setCursor(Qt.CursorShape.PointingHandCursor)
        confirm.setStyleSheet(ghost_button_style(
            colors['accent'], colors['btn_bg'], colors['btn_hover']))
        confirm.setDefault(True)
        confirm.clicked.connect(self.finish)
        buttons.addWidget(confirm)
        layout.addLayout(buttons)

        self.setStyleSheet(f"QDialog {{ background-color: {colors['bg_tab_pane']}; }}")

    def finish(self):
        self.confirmed = True
        self.accept()


def ask_archive(parent, title, file_path, colors, is_dark,
                archive_shortcut, drawer_shortcut):
    """Returns True if the document should be archived."""
    dialog = ConfirmArchiveDialog(parent, title, file_path, colors, is_dark,
                                  archive_shortcut, drawer_shortcut)
    dialog.exec()
    return dialog.confirmed
