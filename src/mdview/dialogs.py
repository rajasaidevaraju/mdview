"""Themed dialogs, drawn with the app's own palette and SVG icons."""

import html
import os

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QMessageBox, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QVBoxLayout)

from .fonts import mono_stack
from .icons import svg_icon, svg_pixmap
from .styles import ghost_button_style

SAVE = "save"
DISCARD = "discard"
CANCEL = "cancel"


WARNING = "warning"
ERROR = "error"
INFO = "info"


class MessageDialog(QDialog):
    """A notice with one OK button, in place of Qt's stock message boxes,
    whose icons come from the desktop's theme rather than the app's."""

    def __init__(self, parent, heading, text, colors, is_dark, kind):
        super().__init__(parent)
        self.setWindowTitle(heading)
        self.setModal(True)
        self.setMinimumWidth(440)

        icon_name, color = {
            WARNING: ("alert", is_dark and '#e8a33d' or '#c9700d'),
            ERROR: ("alert-circle", is_dark and '#e06c75' or '#c0392b'),
            INFO: ("info", colors['accent']),
        }[kind]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(18)

        message_row = QHBoxLayout()
        message_row.setSpacing(16)
        icon = QLabel()
        icon.setPixmap(svg_pixmap(icon_name, color, 34, self.devicePixelRatioF()))
        icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        message_row.addWidget(icon)

        body = html.escape(text).replace("\n", "<br>")
        label = QLabel(f"<b>{html.escape(heading)}</b><br>"
                       f"<span style='opacity: 0.8;'>{body}</span>")
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label.setStyleSheet(f"color: {colors['text_main']}; font-size: 14px;")
        message_row.addWidget(label, 1)
        layout.addLayout(message_row)

        buttons = QHBoxLayout()
        buttons.addStretch()
        ok = QPushButton(" OK")
        ok.setIcon(svg_icon("check", colors['accent']))
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.setStyleSheet(ghost_button_style(
            colors['accent'], colors['btn_bg'], colors['btn_hover']))
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        buttons.addWidget(ok)
        layout.addLayout(buttons)

        self.setStyleSheet(f"QDialog {{ background-color: {colors['bg_tab_pane']}; }}")


def show_message(parent, heading, text, colors, is_dark, kind=WARNING):
    """A themed notice; returns once it is dismissed."""
    MessageDialog(parent, heading, text, colors, is_dark, kind).exec()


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


def ask_save_conflict(parent, title, exists):
    dialog = QMessageBox(parent)
    dialog.setWindowTitle("Document changed on disk")
    dialog.setTextFormat(Qt.TextFormat.PlainText)
    status = "changed" if exists else "was removed"
    dialog.setText(f"“{title}” {status} since you opened it for editing.")
    role = QMessageBox.ButtonRole
    keep = dialog.addButton("Keep editing", role.RejectRole)
    reload = dialog.addButton("Reload from disk", role.DestructiveRole) if exists else None
    overwrite = dialog.addButton("Overwrite" if exists else "Recreate", role.AcceptRole)
    dialog.setDefaultButton(keep)
    dialog.setEscapeButton(keep)
    dialog.exec()
    if dialog.clickedButton() is overwrite:
        return SAVE
    if reload is not None and dialog.clickedButton() is reload:
        return DISCARD
    return CANCEL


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
            f"It leaves the explorer. Nothing is deleted — "
            f"<code>{os.path.basename(file_path)}</code> moves to the docs "
            f"folder's <code>archive/</code> subfolder, and you can read it or "
            f"bring it back from the archive ({drawer_shortcut}).</span>")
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


class ConfirmDeleteDialog(QDialog):
    """Confirms moving a document to the trash. Cancel is the default."""

    def __init__(self, parent, title, file_path, colors, is_dark, dirty=False,
                 window_title="Delete document", message=None):
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.setModal(True)
        self.setMinimumWidth(470)
        self.confirmed = False
        danger = is_dark and '#e06c75' or '#c0392b'

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(18)

        message_row = QHBoxLayout()
        message_row.setSpacing(16)
        icon = QLabel()
        icon.setPixmap(svg_pixmap("discard", danger, 34, self.devicePixelRatioF()))
        icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        message_row.addWidget(icon)

        if message is None:
            message = (f"<code>{html.escape(os.path.basename(file_path))}</code> is "
                       "moved to the trash; you can restore it from there.")
            unsaved = " Its unsaved changes are lost." if dirty else ""
        else:
            unsaved = " Unsaved changes in them are lost." if dirty else ""
        text = QLabel(
            f"<b>Delete “{html.escape(title)}”?</b><br><span style='opacity: 0.8;'>"
            f"{message}{unsaved}</span>")
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setWordWrap(True)
        text.setStyleSheet(f"color: {colors['text_main']}; font-size: 14px;")
        message_row.addWidget(text, 1)
        layout.addLayout(message_row)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch()

        muted = is_dark and '#b0b0b0' or '#5d6d7e'
        cancel = QPushButton(" Cancel")
        cancel.setIcon(svg_icon("cancel", muted))
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.setStyleSheet(ghost_button_style(
            muted, colors['btn_bg'], colors['btn_hover']))
        # Enter should never be the key that deletes
        cancel.setDefault(True)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)

        confirm = QPushButton(" Move to Trash")
        confirm.setIcon(svg_icon("discard", danger))
        confirm.setCursor(Qt.CursorShape.PointingHandCursor)
        confirm.setStyleSheet(ghost_button_style(
            danger, colors['btn_bg'], colors['btn_hover']))
        confirm.setAutoDefault(False)
        confirm.clicked.connect(self.finish)
        buttons.addWidget(confirm)
        layout.addLayout(buttons)

        self.setStyleSheet(f"QDialog {{ background-color: {colors['bg_tab_pane']}; }}")

    def finish(self):
        self.confirmed = True
        self.accept()


def ask_delete(parent, title, file_path, colors, is_dark, dirty=False):
    """Returns True if the document should be moved to the trash."""
    dialog = ConfirmDeleteDialog(parent, title, file_path, colors, is_dark, dirty)
    dialog.exec()
    return dialog.confirmed


def ask_delete_folder(parent, name, count, colors, is_dark, dirty=False):
    """Returns True if a folder and everything in it should go to the trash."""
    documents = (f"its {count} document{'s' if count != 1 else ''}" if count
                 else "everything in it")
    dialog = ConfirmDeleteDialog(
        parent, name, None, colors, is_dark, dirty,
        window_title="Delete folder",
        message=(f"The folder <code>{html.escape(name)}</code> and {documents} "
                 "are moved to the trash; you can restore them from there."))
    dialog.exec()
    return dialog.confirmed


class RenameDialog(QDialog):
    """Asks for a document's name; the .md extension is implied.

    Renaming by default; Save passes its own wording for a new document."""

    def __init__(self, parent, title, colors, is_dark, problem=None,
                 window_title="Rename document", heading=None, action="Rename",
                 icon_name="edit", hint="The file keeps its .md extension"):
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.setModal(True)
        self.setMinimumWidth(470)
        self.name = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(14)

        message_row = QHBoxLayout()
        message_row.setSpacing(16)
        icon = QLabel()
        icon.setPixmap(svg_pixmap(icon_name, colors['accent'], 34,
                                  self.devicePixelRatioF()))
        icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        message_row.addWidget(icon)

        text_column = QVBoxLayout()
        text_column.setSpacing(10)
        heading = QLabel(f"<b>{html.escape(heading or f'Rename “{title}”')}</b>")
        heading.setTextFormat(Qt.TextFormat.RichText)
        heading.setStyleSheet(f"color: {colors['text_main']}; font-size: 14px;")
        text_column.addWidget(heading)

        self.input = QLineEdit(title)
        self.input.selectAll()
        self.input.setStyleSheet(
            f"QLineEdit {{ background: {colors['bg_tab']}; color: {colors['text_main']};"
            f" border: 1px solid {colors['border']}; border-radius: 4px;"
            f" padding: 5px 10px; font-size: 14px;"
            f" selection-background-color: {colors['selection_bg']};"
            f" selection-color: white; }}"
            f" QLineEdit:focus {{ border-color: {colors['accent']}; }}")
        self.input.returnPressed.connect(self.finish)
        text_column.addWidget(self.input)

        if problem:
            error = QLabel(html.escape(problem))
            error.setWordWrap(True)
            error.setStyleSheet(
                f"color: {is_dark and '#e06c75' or '#c0392b'}; font-size: 12px;")
            text_column.addWidget(error)
        message_row.addLayout(text_column, 1)
        layout.addLayout(message_row)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        hint = QLabel(hint)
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
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)

        confirm = QPushButton(f" {action}")
        confirm.setIcon(svg_icon("check", colors['accent']))
        confirm.setCursor(Qt.CursorShape.PointingHandCursor)
        confirm.setStyleSheet(ghost_button_style(
            colors['accent'], colors['btn_bg'], colors['btn_hover']))
        confirm.setAutoDefault(False)
        confirm.clicked.connect(self.finish)
        buttons.addWidget(confirm)
        layout.addLayout(buttons)

        self.setStyleSheet(f"QDialog {{ background-color: {colors['bg_tab_pane']}; }}")
        self.input.setFocus()

    def finish(self):
        self.name = self.input.text()
        self.accept()


def ask_rename(parent, title, colors, is_dark, problem=None, suggested=None):
    """Returns the typed name, or None if cancelled."""
    dialog = RenameDialog(parent, title, colors, is_dark, problem)
    if suggested is not None:
        dialog.input.setText(suggested)
        dialog.input.selectAll()
    dialog.exec()
    return dialog.name


def ask_save_name(parent, title, colors, is_dark, problem=None, folder=""):
    """The name for a never-saved document, without .md; None if cancelled.

    `folder` is the subfolder it goes in, relative to the docs folder."""
    where = f"the “{folder}” folder" if folder else "the docs folder"
    dialog = RenameDialog(parent, title, colors, is_dark, problem,
                          window_title="Save document", heading="Save new document",
                          action="Save", icon_name="save",
                          hint=f"Saved in {where} as a .md file")
    dialog.exec()
    return dialog.name


def ask_folder_name(parent, name, colors, is_dark, problem=None, rename=False,
                    within="", suggested=None):
    """A folder's name, to make one or to rename one; None if cancelled."""
    where = f"inside “{within}”" if within else "in the docs folder"
    dialog = RenameDialog(
        parent, name, colors, is_dark, problem,
        window_title="Rename folder" if rename else "New folder",
        heading=f"Rename folder “{name}”" if rename else "New folder",
        action="Rename" if rename else "Create", icon_name="folder",
        hint=("Its documents move with it" if rename
              else f"A subfolder {where}, to group documents"))
    if suggested is not None:
        dialog.input.setText(suggested)
        dialog.input.selectAll()
    dialog.exec()
    return dialog.name


class ConvertToUtf8Dialog(QDialog):
    """Explains that only UTF-8 opens, and offers to convert when that is safe."""

    PREVIEW_LINES = 8
    PREVIEW_WIDTH = 90

    def __init__(self, parent, title, error, colors, is_dark):
        super().__init__(parent)
        self.setWindowTitle("Only UTF-8 files can be opened")
        self.setModal(True)
        self.setMinimumWidth(500)
        self.confirmed = False
        can_convert = error.encoding is not None
        name = html.escape(os.path.basename(error.path))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(18)

        message_row = QHBoxLayout()
        message_row.setSpacing(16)
        icon = QLabel()
        icon.setPixmap(svg_pixmap("alert", colors['accent'], 34,
                                  self.devicePixelRatioF()))
        icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        message_row.addWidget(icon)

        if can_convert:
            detail = (f"It looks like <b>{html.escape(error.encoding_name)}</b>. "
                      "Convert it to UTF-8? The file is rewritten in place; "
                      "check the preview below reads correctly first.")
        else:
            detail = ("It doesn't look like text in any encoding that can be "
                      "converted safely, so it can't be opened.")
        text = QLabel(
            f"<b>“{html.escape(title)}” is not a UTF-8 file.</b><br>"
            f"<span style='opacity: 0.8;'>Only UTF-8 files can be opened. "
            f"<code>{name}</code>: {detail}</span>")
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setWordWrap(True)
        text.setStyleSheet(f"color: {colors['text_main']}; font-size: 14px;")
        message_row.addWidget(text, 1)
        layout.addLayout(message_row)

        if can_convert:
            lines = error.text.splitlines()[:self.PREVIEW_LINES]
            shown = "\n".join(line if len(line) <= self.PREVIEW_WIDTH
                               else line[:self.PREVIEW_WIDTH - 1] + "…"
                               for line in lines)
            preview = QLabel(shown or "(the file is empty)")
            preview.setTextFormat(Qt.TextFormat.PlainText)
            preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            preview.setStyleSheet(
                f"QLabel {{ color: {colors['html_text']};"
                f" background-color: {colors['code_bg']};"
                f" border: 1px solid {colors['pre_border']}; border-radius: 6px;"
                f" padding: 8px 10px; font-family: {mono_stack()}; font-size: 12px; }}")
            layout.addWidget(preview)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch()
        muted = is_dark and '#b0b0b0' or '#5d6d7e'
        cancel = QPushButton(" Cancel" if can_convert else " OK")
        cancel.setIcon(svg_icon("cancel", muted))
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.setStyleSheet(ghost_button_style(
            muted, colors['btn_bg'], colors['btn_hover']))
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)

        if can_convert:
            convert = QPushButton(" Convert to UTF-8")
            convert.setIcon(svg_icon("save", colors['accent']))
            convert.setCursor(Qt.CursorShape.PointingHandCursor)
            convert.setStyleSheet(ghost_button_style(
                colors['accent'], colors['btn_bg'], colors['btn_hover']))
            convert.setDefault(True)
            convert.clicked.connect(self.finish)
            buttons.addWidget(convert)
        else:
            cancel.setDefault(True)
        layout.addLayout(buttons)

        self.setStyleSheet(f"QDialog {{ background-color: {colors['bg_tab_pane']}; }}")

    def finish(self):
        self.confirmed = True
        self.accept()


def ask_convert_to_utf8(parent, title, error, colors, is_dark):
    """Returns True if the file should be converted to UTF-8."""
    dialog = ConvertToUtf8Dialog(parent, title, error, colors, is_dark)
    dialog.exec()
    return dialog.confirmed
