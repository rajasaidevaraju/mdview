"""A tab bar that scrolls like a modern editor's when its tabs overflow.

Qt's own overflow handling is a pair of small platform-styled arrow buttons
squeezed against the right edge, and a mouse wheel over the tabs switches the
active document. Here the wheel (or a touchpad swipe) scrolls the strip
instead, hidden tabs fade out at the edges, and themed chevrons plus a list of
every tab sit at the end of the strip, shown only while the tabs overflow.
"""

from PyQt6.QtCore import QEvent, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QLinearGradient, QPainter
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QTabBar, QToolButton, QToolTip,
                             QWidget)

from .context_menu import ContextMenu
from .icons import svg_icon

# Width of the fade over tabs cut off at either edge
FADE_WIDTH = 36
# One wheel notch is 120 units; a touchpad reports pixels instead
WHEEL_NOTCH = 120
PIXELS_PER_STEP = 48
# Side of the square overflow buttons
BUTTON_SIZE = 28


class ScrollingTabBar(QTabBar):
    # Emitted whenever overflow or the scroll position may have changed
    scroll_state_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._fade_color = QColor(0, 0, 0)
        self._wheel_rest = 0
        # index -> tooltip text, asked at hover time so it is never stale;
        # None falls back to each tab's own tabToolTip
        self.tooltip_provider = None
        # Qt reports layout changes in bursts; settle once per event loop turn
        self._notify = QTimer(self)
        self._notify.setSingleShot(True)
        self._notify.setInterval(0)
        self._notify.timeout.connect(self.scroll_state_changed)
        self.currentChanged.connect(lambda _: self._schedule_notify())

    def set_fade_color(self, color):
        self._fade_color = QColor(color)
        self.update()

    # --- Qt's built-in scroll buttons, kept as the scrolling engine ---
    #
    # The style sheet shrinks them to zero width (QTabBar::scroller), but Qt
    # still tracks the scroll offset through them and enables each one only
    # while there is something to scroll to in its direction.

    def _scroll_button(self, arrow):
        for button in self.findChildren(QToolButton):
            if button.parent() is self and button.arrowType() == arrow:
                return button
        return None

    def can_scroll_left(self):
        button = self._scroll_button(Qt.ArrowType.LeftArrow)
        return button is not None and button.isVisible() and button.isEnabled()

    def can_scroll_right(self):
        button = self._scroll_button(Qt.ArrowType.RightArrow)
        return button is not None and button.isVisible() and button.isEnabled()

    def scroll_by_tabs(self, steps):
        """Scroll `steps` tabs right (positive) or left, without switching tabs."""
        arrow = Qt.ArrowType.RightArrow if steps > 0 else Qt.ArrowType.LeftArrow
        button = self._scroll_button(arrow)
        for _ in range(abs(steps)):
            if button is None or not button.isEnabled():
                break
            button.click()
        self._schedule_notify()

    def tab_tooltip(self, index):
        if self.tooltip_provider is not None:
            return self.tooltip_provider(index)
        return self.tabToolTip(index)

    def overflowing(self):
        """Whether the tabs need more room than the whole tab widget offers.

        Measured against the parent rather than this bar, so showing the
        overflow controls (which narrows the bar) can't flip the answer.
        """
        if self.count() == 0:
            return False
        needed = sum(self.tabSizeHint(i).width() for i in range(self.count()))
        available = (self.parentWidget() or self).width()
        return needed > available

    # --- Events ---

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip and self.tooltip_provider is not None:
            index = self.tabAt(event.pos())
            text = self.tab_tooltip(index) if index >= 0 else ""
            if text:
                # Tied to the tab's rect, so moving onto the next tab asks again
                QToolTip.showText(event.globalPos(), text, self, self.tabRect(index))
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().event(event)

    def wheelEvent(self, event):
        if self.count() == 0:
            return
        if not self.overflowing():
            # Nothing to scroll: swallow it rather than switch documents
            event.accept()
            return
        # Positive deltas point back toward the start (up, or left), so they
        # count as scrolling left
        pixel = event.pixelDelta()
        if not pixel.isNull():
            # Touchpad: horizontal swipes, or vertical ones, both move the strip
            delta = pixel.x() if abs(pixel.x()) > abs(pixel.y()) else pixel.y()
            amount = -delta * WHEEL_NOTCH / PIXELS_PER_STEP
        else:
            angle = event.angleDelta()
            amount = -(angle.x() if abs(angle.x()) > abs(angle.y()) else angle.y())
        if amount * self._wheel_rest < 0:
            # Changed direction: don't let the old remainder eat the new scroll
            self._wheel_rest = 0
        self._wheel_rest += amount
        steps = int(self._wheel_rest / WHEEL_NOTCH)
        if steps:
            self._wheel_rest -= steps * WHEEL_NOTCH
            self.scroll_by_tabs(steps)
        event.accept()

    def tabLayoutChange(self):
        super().tabLayoutChange()
        self._schedule_notify()

    def tabInserted(self, index):
        super().tabInserted(index)
        self._schedule_notify()

    def tabRemoved(self, index):
        super().tabRemoved(index)
        self._schedule_notify()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._schedule_notify()

    def _schedule_notify(self):
        self._notify.start()

    def paintEvent(self, event):
        super().paintEvent(event)
        left, right = self.can_scroll_left(), self.can_scroll_right()
        if not (left or right):
            return
        painter = QPainter(self)
        clear = QColor(self._fade_color)
        clear.setAlpha(0)
        if left:
            gradient = QLinearGradient(0, 0, FADE_WIDTH, 0)
            gradient.setColorAt(0.0, self._fade_color)
            gradient.setColorAt(1.0, clear)
            painter.fillRect(0, 0, FADE_WIDTH, self.height(), gradient)
        if right:
            x = self.width() - FADE_WIDTH
            gradient = QLinearGradient(x, 0, self.width(), 0)
            gradient.setColorAt(0.0, clear)
            gradient.setColorAt(1.0, self._fade_color)
            painter.fillRect(x, 0, FADE_WIDTH, self.height(), gradient)
        painter.end()


class TabOverflowControls(QWidget):
    """‹ › and a list of every tab, for the corner of the tab widget."""

    def __init__(self, tabs, bar, parent=None):
        super().__init__(parent)
        self.tabs = tabs
        self.bar = bar
        self.colors = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 8, 0)
        layout.setSpacing(2)
        self.left_btn = self._button("Scroll tabs left", lambda: bar.scroll_by_tabs(-1))
        self.right_btn = self._button("Scroll tabs right", lambda: bar.scroll_by_tabs(1))
        self.list_btn = self._button("Show all open documents", self.show_tab_list)
        for button in (self.left_btn, self.right_btn, self.list_btn):
            layout.addWidget(button)
        # Pressing and holding a chevron keeps scrolling
        for button in (self.left_btn, self.right_btn):
            button.setAutoRepeat(True)
            button.setAutoRepeatDelay(350)
            button.setAutoRepeatInterval(90)

        bar.scroll_state_changed.connect(self.refresh)
        self.hide()

    def _button(self, tooltip, slot):
        button = QToolButton(self)
        button.setObjectName("tabOverflowButton")
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setAutoRaise(True)
        button.setFixedSize(QSize(BUTTON_SIZE, BUTTON_SIZE))
        button.setIconSize(QSize(16, 16))
        button.clicked.connect(slot)
        return button

    def apply_colors(self, colors):
        self.colors = colors
        normal, disabled = colors['text_main'], colors['text_disabled']
        for button, name in ((self.left_btn, "chevron-left"),
                             (self.right_btn, "chevron-right"),
                             (self.list_btn, "chevron-down")):
            icon = svg_icon(name, normal, 16)
            # Qt's automatic disabled tint is too faint on dark themes
            icon.addPixmap(svg_icon(name, disabled, 16).pixmap(16, 16),
                           icon.Mode.Disabled)
            button.setIcon(icon)
        self.setStyleSheet(f"""
            QToolButton#tabOverflowButton {{
                border: none;
                border-radius: 6px;
                background: transparent;
                padding: 0px;
            }}
            QToolButton#tabOverflowButton:hover:enabled {{
                background-color: {colors['tab_hover_bg']};
            }}
            QToolButton#tabOverflowButton:pressed {{
                background-color: {colors['btn_hover']};
            }}
        """)
        self.bar.set_fade_color(colors['bg_main'])

    def refresh(self):
        overflowing = self.bar.overflowing()
        # Qt sizes and bottom-aligns the corner widget from its size hint, so
        # pad the hint out to the bar's full height with the buttons centred
        spare = max(0, self.bar.sizeHint().height() - BUTTON_SIZE)
        margins = self.layout().contentsMargins()
        if overflowing and (margins.top(), margins.bottom()) != (spare // 2, spare - spare // 2):
            self.layout().setContentsMargins(margins.left(), spare // 2,
                                             margins.right(), spare - spare // 2)
            QApplication.postEvent(self.tabs, QEvent(QEvent.Type.LayoutRequest))
        if overflowing != self.isVisible():
            self.setVisible(overflowing)
            # The corner appeared or went: have the tab widget re-lay out the
            # bar around it
            QApplication.postEvent(self.tabs, QEvent(QEvent.Type.LayoutRequest))
        self.left_btn.setEnabled(self.bar.can_scroll_left())
        self.right_btn.setEnabled(self.bar.can_scroll_right())
        self.bar.update()

    def show_tab_list(self):
        menu = ContextMenu(self)
        menu.setToolTipsVisible(True)
        check = svg_icon("check", self.colors['accent'], 15) if self.colors else None
        current = self.tabs.currentIndex()
        for index in range(self.tabs.count()):
            action = menu.addAction(self.tabs.tabText(index))
            tooltip = self.bar.tab_tooltip(index)
            if tooltip:
                action.setToolTip(tooltip)
            if index == current and check is not None:
                action.setIcon(check)
            action.triggered.connect(lambda _, i=index: self.tabs.setCurrentIndex(i))
        # Right-aligned under the button, so it opens toward the window
        anchor = self.list_btn.mapToGlobal(self.list_btn.rect().bottomRight())
        anchor.setX(anchor.x() - menu.card_width())
        menu.exec(anchor)
