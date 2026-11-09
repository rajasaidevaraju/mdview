"""Context menu with a visible affordance for disabled entries."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMenu


class ContextMenu(QMenu):
    """Context menu that shows a "not allowed" cursor over disabled entries.

    Qt style sheets have no `cursor` property, so the hovered action has to be
    tracked by hand to give disabled items a visible affordance.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        # The menu is a window of its own; without this its square frame and
        # shadow show around the rounded panel the style sheet draws
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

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
