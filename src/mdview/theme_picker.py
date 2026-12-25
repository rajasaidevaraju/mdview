"""The toolbar's theme dropdown: System, Light or Dark, as icons only."""

import sys

from PyQt6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLabel,
                             QListView, QSizePolicy, QStyle, QStyledItemDelegate)

from .icons import svg_icon, svg_pixmap

# The choices, in order, with their icons
THEME_ICONS = {"System": "monitor", "Light": "sun", "Dark": "moon"}

ICON_SIZE = 16
# Space between the button and the list below it
POPUP_GAP = 4
ROW_HEIGHT = 40


class ThemeRow(QStyledItemDelegate):
    """A row of the open list: its icon centred on a rounded tile, filled
    for the theme in use. A style sheet can't tell that row from a hovered
    one."""

    def __init__(self, picker):
        super().__init__(picker)
        self.picker = picker

    def sizeHint(self, option, index):
        return QSize(ICON_SIZE + 22, ROW_HEIGHT)

    def paint(self, painter, option, index):
        colors = self.picker.colors or {}
        chosen = index.row() == self.picker.currentIndex()
        pointed = bool(option.state & (QStyle.StateFlag.State_Selected
                                       | QStyle.StateFlag.State_MouseOver))
        rect = QRectF(option.rect).adjusted(0, 3, 0, -3)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if chosen or pointed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors.get('tonal_bg' if chosen else 'btn_hover', '#3c3c3c')))
            painter.drawRoundedRect(rect, 6, 6)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if icon is not None:
            icon.paint(painter, option.rect, Qt.AlignmentFlag.AlignCenter)
        painter.restore()


class ThemePicker(QComboBox):
    """Icons only, to keep the toolbar short; each says its name as a
    tooltip, and the theme in use wears the accent."""

    # The mode picked: "System", "Light" or "Dark"
    mode_changed = pyqtSignal(str)

    def __init__(self, mode):
        super().__init__()
        self.colors = None
        self.setObjectName("themePicker")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        # A plain list view: the default one draws menu-style items that
        # ignore the style sheet's padding and rounding
        self.setView(QListView())
        self.view().setCursor(Qt.CursorShape.PointingHandCursor)
        self.view().setMouseTracking(True)
        self.setItemDelegate(ThemeRow(self))
        for name in THEME_ICONS:
            self.addItem("", name)
            self.setItemData(self.count() - 1, name, Qt.ItemDataRole.ToolTipRole)
        self.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.setCurrentIndex(max(0, self.findData(mode)))
        self._update_tooltip()
        self.currentIndexChanged.connect(self._on_index_changed)

        # The popup is a window of its own; without this it draws a square
        # frame around the rounded list
        popup = self.view().window()
        popup.setWindowFlags(popup.windowFlags() | Qt.WindowType.FramelessWindowHint
                             | Qt.WindowType.NoDropShadowWindowHint)
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        # The arrow is an overlay, so it can take the theme's colour
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 7, 0)
        layout.addStretch()
        self.arrow = QLabel()
        self.arrow.setStyleSheet("background: transparent;")
        self.arrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.arrow)

    def mode(self):
        return self.currentData()

    def _on_index_changed(self, _index):
        self._update_tooltip()
        self.mode_changed.emit(self.mode())

    def _update_tooltip(self):
        self.setToolTip(f"Theme: {self.mode()}")

    def sizeHint(self):
        # Icon, then room for the arrow overlay; QComboBox would size it for
        # text it never shows
        return QSize(ICON_SIZE + 38, 32)

    minimumSizeHint = sizeHint

    def apply_colors(self, colors, is_dark):
        """Icons in the palette's colours, the theme in use in the accent."""
        self.colors = colors
        muted = colors['text_muted']
        for i in range(self.count()):
            color = colors['tonal_text'] if i == self.currentIndex() else muted
            self.setItemIcon(i, svg_icon(THEME_ICONS[self.itemData(i)], color, ICON_SIZE))
        self.arrow.setPixmap(svg_pixmap("chevron-down", muted, 12, self.devicePixelRatioF()))

    def wheelEvent(self, event):
        # Scrolling past the closed picker must not switch the theme
        event.ignore()

    def showPopup(self):
        # Item views remember the row last hovered even after the popup
        # closed, and would open with that row lit instead of the current one
        viewport = self.view().viewport()
        QApplication.sendEvent(viewport, QEvent(QEvent.Type.Leave))
        effect = Qt.UIEffect.UI_AnimateCombo
        animated = QApplication.isEffectEnabled(effect)
        if sys.platform == "win32":
            # Qt unrolls a picture of the list there, with black corners and
            # a shadow of its own, and then swaps it for the real one
            QApplication.setEffectEnabled(effect, False)
        super().showPopup()
        if sys.platform == "win32":
            QApplication.setEffectEnabled(effect, animated)
        self.view().setCurrentIndex(self.model().index(self.currentIndex(), 0))
        # As wide as the button, not wider: the rows hold only an icon
        popup = self.view().window()
        popup.setFixedWidth(self.width())
        # See-through space in the popup itself: Wayland won't let it be moved
        above = popup.mapToGlobal(QPoint(0, 0)).y() < self.mapToGlobal(QPoint(0, 0)).y()
        popup.layout().setContentsMargins(0, 0 if above else POPUP_GAP,
                                          0, POPUP_GAP if above else 0)
        rows = sum(self.view().sizeHintForRow(i) for i in range(self.count()))
        frame = self.view().height() - self.view().viewport().height()
        popup.setFixedHeight(rows + frame + POPUP_GAP)
