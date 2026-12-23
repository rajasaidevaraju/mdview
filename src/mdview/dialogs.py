"""Themed dialogs: floating cards drawn with the app's own palette.

Every dialog is a CardDialog: frameless, so the desktop's title bar and its
window buttons don't sit over a two-line question, and drawn as a rounded
card with a soft shadow, like the context menus and toasts. A header puts the
icon in a tinted tile beside a short title and one muted line; the footer
holds an optional hint on the left and the buttons on the right, the main
action filled.
"""

import html
import os

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QVBoxLayout)

from .floating import SHADOW, paint_shadow, window_theme
from .fonts import mono_stack
from .icons import svg_pixmap
from .styles import font_rule

SAVE = "save"
DISCARD = "discard"
CANCEL = "cancel"

WARNING = "warning"
ERROR = "error"
INFO = "info"

RADIUS = 12
ICON_TILE = 36

# Button roles: a grey chip, the filled main action, and a filled
# destructive one
SECONDARY = "secondary"
PRIMARY = "primary"
DANGER = "danger"


def danger_color(is_dark):
    return '#e5534b' if is_dark else '#c0392b'


def warning_color(is_dark):
    return '#e8a33d' if is_dark else '#c9700d'


def card_stylesheet(colors, is_dark):
    danger = '#c93c37' if is_dark else '#c0392b'
    danger_hover = '#d9534f' if is_dark else '#a93226'
    accent_hover = '#086bb6' if is_dark else colors['accent_hover']
    return f"""
        {font_rule()}
        QDialog {{ background: transparent; }}
        QLabel {{ color: {colors['text_main']}; background: transparent; }}
        QLabel#cardTitle {{
            color: {colors['heading']};
            font-size: 15px;
            font-weight: 600;
        }}
        QLabel#cardBody {{
            color: {colors['text_muted']};
            font-size: 13px;
        }}
        QLabel#cardHint {{
            color: {colors['text_muted']};
            font-size: 11px;
        }}
        QLabel#cardError {{
            color: {danger_color(is_dark)};
            font-size: 12px;
        }}
        QPushButton {{
            border: 1px solid transparent;
            border-radius: 7px;
            padding: 6px 16px;
            min-height: 20px;
            font-size: 13px;
        }}
        QPushButton:focus {{
            border-color: {colors['accent_hover']};
        }}
        QPushButton[role="secondary"] {{
            background: {colors['btn_bg']};
            color: {colors['text_main']};
        }}
        QPushButton[role="secondary"]:hover {{ background: {colors['btn_hover']}; }}
        QPushButton[role="primary"] {{
            background: {colors['accent']};
            color: #ffffff;
            font-weight: 600;
        }}
        QPushButton[role="primary"]:hover {{ background: {accent_hover}; }}
        QPushButton[role="danger"] {{
            background: {danger};
            color: #ffffff;
            font-weight: 600;
        }}
        QPushButton[role="danger"]:hover {{ background: {danger_hover}; }}
        QPushButton[role="primary"]:focus, QPushButton[role="danger"]:focus {{
            border-color: {colors['popup_bg']};
        }}
        QLineEdit {{
            background: {colors['bg_tab']};
            color: {colors['text_main']};
            border: 1px solid {colors['popup_border']};
            border-radius: 7px;
            padding: 6px 10px;
            font-size: 13px;
            selection-background-color: {colors['selection_bg']};
            selection-color: white;
        }}
        QLineEdit:focus {{ border-color: {colors['accent']}; }}
    """


class CardDialog(QDialog):
    """A frameless, rounded card with a header, content and a footer."""

    def __init__(self, parent, colors=None, is_dark=None, width=420):
        super().__init__(parent)
        if colors is None:
            colors, is_dark = window_theme(parent)
        self.colors, self.is_dark = colors, is_dark
        self.setModal(True)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumWidth(width + 2 * SHADOW)
        self.setStyleSheet(card_stylesheet(colors, is_dark))

        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(SHADOW + 22, SHADOW + 20, SHADOW + 22, SHADOW + 18)
        self.layout_.setSpacing(18)

    # --- Building ---

    def add_header(self, icon_name, tone, title, body=None):
        """The icon in a tinted tile, the title, and a muted line under it.

        `body` is rich text; returns the column, for more under the text."""
        row = QHBoxLayout()
        row.setSpacing(14)
        tile = QLabel()
        tile.setFixedSize(ICON_TILE, ICON_TILE)
        tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tint = QColor(tone)
        tile.setStyleSheet(
            f"background: rgba({tint.red()}, {tint.green()}, {tint.blue()}, 0.16);"
            f" border-radius: 9px;")
        tile.setPixmap(svg_pixmap(icon_name, tone, 18, self.devicePixelRatioF()))
        row.addWidget(tile, 0, Qt.AlignmentFlag.AlignTop)

        column = QVBoxLayout()
        column.setSpacing(4)
        heading = QLabel(html.escape(title))
        heading.setObjectName("cardTitle")
        heading.setWordWrap(True)
        column.addWidget(heading)
        if body:
            text = QLabel(body)
            text.setObjectName("cardBody")
            text.setTextFormat(Qt.TextFormat.RichText)
            text.setWordWrap(True)
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            column.addWidget(text)
        # Keeps a one-line title level with the middle of the tile
        column.setContentsMargins(0, 1 if body else 8, 0, 0)
        row.addLayout(column, 1)
        self.layout_.addLayout(row)
        return column

    def button(self, label, role, slot):
        button = QPushButton(label)
        button.setProperty("role", role)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setAutoDefault(False)
        button.clicked.connect(slot)
        return button

    def add_footer(self, buttons, hint=None, default=None):
        """`buttons` left to right; `default` is the one Enter presses."""
        row = QHBoxLayout()
        row.setSpacing(8)
        if hint:
            label = QLabel(hint)
            label.setObjectName("cardHint")
            row.addWidget(label)
        row.addStretch()
        for button in buttons:
            row.addWidget(button)
        if default is not None:
            default.setDefault(True)
            self._focus = default
        self.layout_.addLayout(row)

    def showEvent(self, event):
        super().showEvent(event)
        # Focus given before the dialog is shown doesn't hold: Qt hands it to
        # the first button, which would wear the ring while Enter presses
        # another
        focus = getattr(self, "_focus", None)
        if focus is not None:
            focus.setFocus()

    # --- Painting ---

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QRectF(self.rect()).adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW)
        paint_shadow(painter, card, RADIUS, self.is_dark)
        painter.setPen(QPen(QColor(self.colors['popup_border']), 1))
        painter.setBrush(QColor(self.colors['popup_bg']))
        painter.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)
        painter.end()


def code(text):
    return f"<code>{html.escape(text)}</code>"


# --- Notices ---

class MessageDialog(CardDialog):
    """A notice with one OK button, in place of Qt's stock message boxes,
    whose icons come from the desktop's theme rather than the app's."""

    def __init__(self, parent, heading, text, colors, is_dark, kind):
        super().__init__(parent, colors, is_dark, width=440)
        icon_name, tone = {
            WARNING: ("alert", warning_color(is_dark)),
            ERROR: ("alert-circle", danger_color(is_dark)),
            INFO: ("info", colors['accent_hover']),
        }[kind]
        self.add_header(icon_name, tone, heading,
                        html.escape(text).replace("\n", "<br>"))
        ok = self.button("OK", PRIMARY, self.accept)
        self.add_footer([ok], default=ok)


def show_message(parent, heading, text, colors, is_dark, kind=WARNING):
    """A themed notice; returns once it is dismissed."""
    MessageDialog(parent, heading, text, colors, is_dark, kind).exec()


# --- Unsaved changes ---

class ChoiceDialog(CardDialog):
    """A question answered by one of several buttons; `choice` says which,
    CANCEL when dismissed."""

    def __init__(self, parent, colors, is_dark, width=420):
        super().__init__(parent, colors, is_dark, width)
        self.choice = CANCEL

    def choose(self, result):
        return lambda: self.finish(result)

    def finish(self, result):
        self.choice = result
        self.accept()


def ask_save_changes(parent, title, colors, is_dark):
    """Returns SAVE, DISCARD or CANCEL."""
    dialog = ChoiceDialog(parent, colors, is_dark)
    dialog.add_header("alert", warning_color(is_dark), f"Save changes to “{title}”?",
                      "Your edits are lost if you don't save them.")
    save = dialog.button("Save", PRIMARY, dialog.choose(SAVE))
    dialog.add_footer([dialog.button("Don't save", SECONDARY, dialog.choose(DISCARD)),
                       dialog.button("Cancel", SECONDARY, dialog.reject), save],
                      default=save)
    dialog.exec()
    return dialog.choice


def ask_save_conflict(parent, title, exists):
    """The file changed on disk while it was being edited: SAVE to write
    over it, DISCARD to reload it, CANCEL to keep editing."""
    dialog = ChoiceDialog(parent)
    dialog.add_header("alert", warning_color(dialog.is_dark),
                      f"“{title}” changed on disk" if exists else f"“{title}” was removed",
                      "It changed since you opened it for editing." if exists
                      else "It was deleted or moved since you opened it for editing.")
    keep = dialog.button("Keep editing", SECONDARY, dialog.reject)
    buttons = [keep]
    if exists:
        buttons.insert(0, dialog.button("Reload from disk", SECONDARY,
                                        dialog.choose(DISCARD)))
    buttons.append(dialog.button("Overwrite" if exists else "Recreate", PRIMARY,
                                 dialog.choose(SAVE)))
    dialog.add_footer(buttons, default=keep)
    dialog.exec()
    return dialog.choice


# --- Archive and delete ---

def _confirm(parent, colors, is_dark, icon_name, tone, title, body, action, role,
             hint=None, safe_default=False):
    dialog = ChoiceDialog(parent, colors, is_dark)
    dialog.add_header(icon_name, tone, title, body)
    cancel = dialog.button("Cancel", SECONDARY, dialog.reject)
    confirm = dialog.button(action, role, dialog.choose(SAVE))
    dialog.add_footer([cancel, confirm], hint=hint,
                      default=cancel if safe_default else confirm)
    dialog.exec()
    return dialog.choice == SAVE


def ask_archive(parent, title, file_path, colors, is_dark,
                archive_shortcut, drawer_shortcut):
    """Returns True if the document should be archived."""
    return _confirm(parent, colors, is_dark, "archive", colors['accent_hover'],
                    f"Archive “{title}”?", "You can bring it back from the archive.",
                    "Archive", PRIMARY, hint=f"{archive_shortcut} skips this")


def ask_delete(parent, title, file_path, colors, is_dark, dirty=False):
    """Returns True if the document should be moved to the trash."""
    body = "It moves to the trash, where you can restore it."
    if dirty:
        body += " Its unsaved changes are lost."
    # Enter should never be the key that deletes
    return _confirm(parent, colors, is_dark, "discard", danger_color(is_dark),
                    f"Delete “{title}”?", body, "Move to Trash", DANGER,
                    safe_default=True)


def ask_delete_several(parent, titles, colors, is_dark, dirty=False):
    """Returns True if all these documents should be moved to the trash."""
    shown = titles if len(titles) <= 6 else titles[:5]
    names = [f"“{html.escape(title)}”" for title in shown]
    if len(shown) < len(titles):
        names.append(f"{len(titles) - len(shown)} more")
    body = (f"{', '.join(names[:-1])} and {names[-1]} move to the trash, "
            "where you can restore them.")
    if dirty:
        body += " Unsaved changes in them are lost."
    return _confirm(parent, colors, is_dark, "discard", danger_color(is_dark),
                    f"Delete {len(titles)} documents?", body, "Move to Trash", DANGER,
                    safe_default=True)


def ask_delete_folder(parent, name, count, colors, is_dark, dirty=False):
    """Returns True if a folder and everything in it should go to the trash."""
    documents = (f"its {count} document{'s' if count != 1 else ''}" if count
                 else "everything in it")
    body = f"The folder and {documents} move to the trash, where you can restore them."
    if dirty:
        body += " Unsaved changes in them are lost."
    return _confirm(parent, colors, is_dark, "discard", danger_color(is_dark),
                    f"Delete folder “{name}”?", body, "Move to Trash", DANGER,
                    safe_default=True)


# --- Names ---

class NameDialog(CardDialog):
    """Asks for a name: a document's (the .md extension implied) or a folder's."""

    def __init__(self, parent, text, colors, is_dark, title, action, icon_name,
                 hint, problem=None):
        super().__init__(parent, colors, is_dark, width=420)
        self.name = None
        column = self.add_header(icon_name, colors['accent_hover'], title, hint)
        self.input = QLineEdit(text)
        self.input.selectAll()
        self.input.returnPressed.connect(self.finish)
        column.addSpacing(8)
        column.addWidget(self.input)
        if problem:
            error = QLabel(html.escape(problem))
            error.setObjectName("cardError")
            error.setWordWrap(True)
            column.addWidget(error)
        confirm = self.button(action, PRIMARY, self.finish)
        self.add_footer([self.button("Cancel", SECONDARY, self.reject), confirm])
        self.input.setFocus()

    def suggest(self, text):
        if text is not None:
            self.input.setText(text)
            self.input.selectAll()

    def finish(self):
        self.name = self.input.text()
        self.accept()


def ask_rename(parent, title, colors, is_dark, problem=None, suggested=None):
    """Returns the typed name, or None if cancelled."""
    dialog = NameDialog(parent, title, colors, is_dark, "Rename document", "Rename",
                        "edit", "It keeps its .md extension.", problem)
    dialog.suggest(suggested)
    dialog.exec()
    return dialog.name


def ask_save_name(parent, title, colors, is_dark, problem=None, folder=""):
    """The name for a never-saved document, without .md; None if cancelled.

    `folder` is the subfolder it goes in, relative to the docs folder."""
    where = f"the “{html.escape(folder)}” folder" if folder else "the docs folder"
    dialog = NameDialog(parent, title, colors, is_dark, "Save new document", "Save",
                        "save", f"Saved in {where} as a .md file.", problem)
    dialog.exec()
    return dialog.name


def ask_folder_name(parent, name, colors, is_dark, problem=None, rename=False,
                    within="", suggested=None):
    """A folder's name, to make one or to rename one; None if cancelled."""
    where = f"inside “{html.escape(within)}”" if within else "in the docs folder"
    dialog = NameDialog(
        parent, name, colors, is_dark,
        "Rename folder" if rename else "New folder",
        "Rename" if rename else "Create", "folder",
        "Its documents move with it." if rename else f"A subfolder {where}.",
        problem)
    dialog.suggest(suggested)
    dialog.exec()
    return dialog.name


# --- Encoding ---

class ConvertToUtf8Dialog(CardDialog):
    """Explains that only UTF-8 opens, and offers to convert when that is safe."""

    PREVIEW_LINES = 8
    PREVIEW_WIDTH = 90

    def __init__(self, parent, title, error, colors, is_dark):
        super().__init__(parent, colors, is_dark, width=480)
        self.confirmed = False
        can_convert = error.encoding is not None
        if can_convert:
            body = (f"{code(os.path.basename(error.path))} looks like "
                    f"<b>{html.escape(error.encoding_name)}</b>. Convert it to UTF-8? "
                    "The file is rewritten in place: check the preview reads correctly.")
        else:
            body = (f"{code(os.path.basename(error.path))} doesn't look like text in "
                    "any encoding that can be converted safely.")
        self.add_header("alert", warning_color(is_dark),
                        f"“{title}” is not a UTF-8 file", body)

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
                f" background-color: {colors['bg_tab']};"
                f" border: 1px solid {colors['popup_border']}; border-radius: 7px;"
                f" padding: 8px 10px; font-family: {mono_stack()}; font-size: 12px; }}")
            self.layout_.addWidget(preview)
            convert = self.button("Convert to UTF-8", PRIMARY, self.finish)
            self.add_footer([self.button("Cancel", SECONDARY, self.reject), convert],
                            default=convert)
        else:
            ok = self.button("OK", PRIMARY, self.reject)
            self.add_footer([ok], default=ok)

    def finish(self):
        self.confirmed = True
        self.accept()


def ask_convert_to_utf8(parent, title, error, colors, is_dark):
    """Returns True if the file should be converted to UTF-8."""
    dialog = ConvertToUtf8Dialog(parent, title, error, colors, is_dark)
    dialog.exec()
    return dialog.confirmed
