"""The app's right-click menus: a floating card with a soft shadow.

Every context menu goes through ContextMenu, including the ones Qt builds
for text fields and the editor, so they all look alike.
"""

import re

from PyQt6.QtCore import QEvent, QObject, QPoint, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter
from PyQt6.QtWidgets import QApplication, QLineEdit, QMenu

from .floating import SHADOW, paint_shadow, window_theme

# Matches the card's border-radius in the style sheet
RADIUS = 8
# Space between the longest label and the shortcut column
SHORTCUT_GAP = 32
SHORTCUT_PIXELS = 12
# The rows' right padding in the style sheet
ITEM_RIGHT_PADDING = 16
# A mnemonic marker: "&" before a letter, or the first of "&&"
MNEMONIC = re.compile(r"&(&?)")


class ContextMenu(QMenu):
    """A rounded card of rows, with shortcuts in a quieter colour.

    The style sheet leaves a transparent margin around the card, and the
    shadow is painted into it. Qt draws a shortcut (the text after a tab) in
    the label's colour, so the menu takes it off the label and draws it
    itself. It also shows a "not allowed" cursor over disabled entries:
    style sheets have no `cursor` property, so the hovered action is tracked
    by hand.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("contextMenu")
        # The menu is a window of its own; without this its square frame and
        # shadow show around the rounded panel the style sheet draws
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.colors, self.is_dark = window_theme(parent)
        self._shortcuts = {}

    # --- Shortcuts ---

    def actionEvent(self, event):
        if event.type() in (QEvent.Type.ActionAdded, QEvent.Type.ActionChanged):
            action = event.action()
            label, tab, shortcut = action.text().partition("\t")
            if tab:
                self._shortcuts[action] = shortcut
            # Qt's own entries ("Cu&t") would show underlined letters that
            # the app's entries don't have; "&&" stays a literal ampersand
            label = MNEMONIC.sub(lambda m: "&&" if m.group(1) else "", label)
            if label != action.text():
                # Sends ActionChanged, which finds nothing more to change
                action.setText(label)
        elif event.type() == QEvent.Type.ActionRemoved:
            self._shortcuts.pop(event.action(), None)
        super().actionEvent(event)
        if event.type() != QEvent.Type.ActionChanged:
            self._fit_shortcuts()

    def _fit_shortcuts(self):
        """Widen the menu by the shortcut column Qt no longer makes room for."""
        self.setMinimumWidth(0)
        if not self._shortcuts:
            return
        self.ensurePolished()
        metrics = self.fontMetrics()
        widest = max(metrics.horizontalAdvance(s) for s in self._shortcuts.values())
        self.setMinimumWidth(super().sizeHint().width() + SHORTCUT_GAP + widest)

    # --- Showing ---

    def exec(self, pos=None, action=None):
        if pos is None:
            return super().exec()
        # Put the card, not its shadow margin, at `pos`
        return super().exec(pos - QPoint(SHADOW, SHADOW), action)

    def card_width(self):
        return self.sizeHint().width() - 2 * SHADOW

    # --- Painting ---

    def paintEvent(self, event):
        painter = QPainter(self)
        card = QRectF(self.rect()).adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW)
        paint_shadow(painter, card, RADIUS, self.is_dark)
        painter.end()

        super().paintEvent(event)

        if not self._shortcuts:
            return
        painter = QPainter(self)
        font = self.font()
        # Shortcuts are a hint, a size under the labels
        font.setPixelSize(SHORTCUT_PIXELS)
        painter.setFont(font)
        normal = QColor(self.colors['popup_shortcut'])
        disabled = QColor(self.colors['text_disabled'])
        for action, shortcut in self._shortcuts.items():
            if not action.isVisible():
                continue
            rect = self.actionGeometry(action).adjusted(0, 0, -ITEM_RIGHT_PADDING, 0)
            if not rect.intersects(event.rect()):
                continue
            painter.setPen(normal if action.isEnabled() else disabled)
            painter.drawText(rect, Qt.AlignmentFlag.AlignRight
                             | Qt.AlignmentFlag.AlignVCenter, shortcut)
        painter.end()

    # --- Cursor ---

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        action = self.actionAt(event.position().toPoint())
        if action is not None and not action.isSeparator() and not action.isEnabled():
            self.setCursor(Qt.CursorShape.ForbiddenCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.setCursor(Qt.CursorShape.ArrowCursor)


def show_standard_menu(widget, standard, global_pos):
    """Show the menu Qt built for `widget` as a ContextMenu instead."""
    menu = ContextMenu(widget)
    for action in standard.actions():
        # Qt's stock icons clash with the app's own
        action.setIcon(QIcon())
    menu.addActions(standard.actions())
    menu.exec(global_pos)
    standard.deleteLater()


class _TextFieldMenus(QObject):
    """Swaps Qt's menu for a ContextMenu in every plain text field."""

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.ContextMenu and isinstance(obj, QLineEdit)
                and obj.contextMenuPolicy() == Qt.ContextMenuPolicy.DefaultContextMenu):
            show_standard_menu(obj, obj.createStandardContextMenu(), event.globalPos())
            return True
        return False


_text_field_menus = None


def restyle_text_field_menus():
    """Once per app: text fields' right-click menus become ContextMenus."""
    global _text_field_menus
    app = QApplication.instance()
    if app is not None and _text_field_menus is None:
        _text_field_menus = _TextFieldMenus()
        app.installEventFilter(_text_field_menus)
        # Gone before Python tears the app down: left to interpreter exit,
        # PyQt's cleanup met it half-freed and segfaulted on every quit
        app.aboutToQuit.connect(_drop_text_field_menus)


def _drop_text_field_menus():
    global _text_field_menus
    app = QApplication.instance()
    if app is not None and _text_field_menus is not None:
        app.removeEventFilter(_text_field_menus)
    _text_field_menus = None
