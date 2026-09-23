"""The toolbar's theme dropdown: System, Light or Dark."""

from PyQt6.QtCore import QEvent, QRect, QSize, Qt
from PyQt6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLabel,
                             QListView, QSizePolicy, QStyledItemDelegate)

from .icons import svg_icon, svg_pixmap

# The choices, in order, with their icons
THEME_ICONS = {"System": "monitor", "Light": "sun", "Dark": "moon"}

ICON_SIZE = 15
CHECK_SIZE = 14


class _CheckDelegate(QStyledItemDelegate):
    """Draws a check beside the theme in use.

    The highlight bar alone can't say which theme that is: in a dropdown it
    follows the pointer, so it marks whatever is under the mouse.
    """

    def __init__(self, picker):
        super().__init__(picker)
        self.picker = picker

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if index.row() != self.picker.currentIndex() or self.picker.check is None:
            return
        rect = option.rect
        target = QRect(rect.right() - CHECK_SIZE - 10,
                       rect.top() + (rect.height() - CHECK_SIZE) // 2,
                       CHECK_SIZE, CHECK_SIZE)
        painter.drawPixmap(target, self.picker.check)


class ThemePicker(QComboBox):
    def __init__(self, mode):
        super().__init__()
        self.check = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Theme")
        # Sized to its longest entry, not stretched across the toolbar
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        # A plain list view: the default one draws menu-style items that
        # ignore the style sheet's padding and rounding
        self.setView(QListView())
        self.view().setCursor(Qt.CursorShape.PointingHandCursor)
        self.view().setItemDelegate(_CheckDelegate(self))
        self.addItems(THEME_ICONS)
        self.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.setCurrentText(mode)

        # The popup is a window of its own; without this it draws a square
        # frame around the rounded list
        popup = self.view().window()
        popup.setWindowFlags(popup.windowFlags() | Qt.WindowType.FramelessWindowHint
                             | Qt.WindowType.NoDropShadowWindowHint)
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        # The arrow is an overlay, so it can take the theme's colour
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 9, 0)
        layout.addStretch()
        self.arrow = QLabel()
        self.arrow.setStyleSheet("background: transparent;")
        self.arrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.arrow)

    def apply_colors(self, colors, is_dark):
        """Icons in the palette's colours, the theme in use in the accent."""
        muted = is_dark and '#9aa5b1' or '#5d6d7e'
        for i in range(self.count()):
            color = colors['accent'] if i == self.currentIndex() else muted
            self.setItemIcon(i, svg_icon(THEME_ICONS[self.itemText(i)], color, ICON_SIZE))
        ratio = self.devicePixelRatioF()
        self.arrow.setPixmap(svg_pixmap("chevron-down", muted, 14, ratio))
        self.check = svg_pixmap("check", colors['accent'], CHECK_SIZE, ratio)

    def showPopup(self):
        # Item views remember the row last hovered even after the popup
        # closed, and would open with that row lit instead of the current one
        viewport = self.view().viewport()
        QApplication.sendEvent(viewport, QEvent(QEvent.Type.Leave))
        super().showPopup()
        self.view().setCurrentIndex(self.model().index(self.currentIndex(), 0))
