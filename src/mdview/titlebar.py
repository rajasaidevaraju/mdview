"""The toolbar as the window's title bar, as in VS Code: one row instead of
the system's title bar above the toolbar.

The window is frameless, so this module gives back what the frame did:
dragging the bar's empty space moves the window, double-clicking it
maximizes, its own buttons minimize, maximize and close, and the window's
edges resize it. Moving and resizing are left to the window system
(startSystemMove / startSystemResize), which also works on Wayland, where
a window can't place itself.

On Windows the system also rounds the corners: see `windows_frame`.
"""

import sys

from PyQt6.QtCore import QEvent, QObject, QRectF, QSize, Qt
from PyQt6.QtGui import QPainter, QPainterPath
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QWidget

from .icons import svg_icon

# How far in from the window's edge the pointer resizes it
RESIZE_MARGIN = 5
# How round the window's corners are, unless it fills the screen
WINDOW_RADIUS = 10
CONTROL_SIZE = QSize(46, 32)

EDGE_CURSORS = {
    Qt.Edge.LeftEdge: Qt.CursorShape.SizeHorCursor,
    Qt.Edge.RightEdge: Qt.CursorShape.SizeHorCursor,
    Qt.Edge.TopEdge: Qt.CursorShape.SizeVerCursor,
    Qt.Edge.BottomEdge: Qt.CursorShape.SizeVerCursor,
    Qt.Edge.LeftEdge | Qt.Edge.TopEdge: Qt.CursorShape.SizeFDiagCursor,
    Qt.Edge.RightEdge | Qt.Edge.BottomEdge: Qt.CursorShape.SizeFDiagCursor,
    Qt.Edge.RightEdge | Qt.Edge.TopEdge: Qt.CursorShape.SizeBDiagCursor,
    Qt.Edge.LeftEdge | Qt.Edge.BottomEdge: Qt.CursorShape.SizeBDiagCursor,
}


def uses_windows_frame():
    """Whether Windows itself, rather than this module, rounds the window."""
    return sys.platform == "win32" and QApplication.platformName() == "windows"


def toggle_maximized(window):
    if window.isMaximized():
        window.showNormal()
    else:
        window.showMaximized()


class WindowControls(QWidget):
    """Minimize, maximize/restore and close, at the bar's right end."""

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 0, 0, 0)
        layout.setSpacing(0)
        self.minimize_btn = self._button("Minimize", window.showMinimized)
        self.maximize_btn = self._button("Maximize", lambda: toggle_maximized(window))
        self.close_btn = self._button("Close", window.close)
        self.close_btn.setObjectName("windowClose")
        for button in (self.minimize_btn, self.maximize_btn, self.close_btn):
            layout.addWidget(button)
        self.colors = None
        window.installEventFilter(self)
        # White on the red hover, which a stylesheet can't say of an icon
        self.close_btn.installEventFilter(self)

    def _button(self, tip, slot):
        button = QPushButton()
        button.setProperty("windowControl", True)
        button.setToolTip(tip)
        button.setFixedSize(CONTROL_SIZE)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(slot)
        return button

    def apply_colors(self, colors):
        self.colors = colors
        self.update_icons()

    def update_icons(self):
        if self.colors is None:
            return
        color = self.colors['text_muted']
        maximized = self.window_.isMaximized()
        self.minimize_btn.setIcon(svg_icon("window-minimize", color, 16))
        self.maximize_btn.setIcon(svg_icon("window-restore" if maximized
                                           else "window-maximize", color, 16))
        self.maximize_btn.setToolTip("Restore" if maximized else "Maximize")
        self._set_close_icon(self.close_btn.underMouse())

    def _set_close_icon(self, hovered):
        if self.colors is not None:
            color = "#ffffff" if hovered else self.colors['text_muted']
            self.close_btn.setIcon(svg_icon("cancel", color, 16))

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Type.WindowStateChange and watched is self.window_:
            self.update_icons()
        elif watched is self.close_btn and kind in (QEvent.Type.Enter, QEvent.Type.Leave):
            self._set_close_icon(kind == QEvent.Type.Enter)
        return False


class WindowCorner(QWidget):
    """Cuts one corner of the window round, through whatever is in it.

    The window is see-through where nothing is painted, so wiping the pixels
    outside the curve leaves the desktop showing there, with a smooth edge
    that a window mask can't give."""

    def __init__(self, window, right, bottom):
        super().__init__(window)
        self.right, self.bottom = right, bottom
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedSize(WINDOW_RADIUS, WINDOW_RADIUS)
        window.installEventFilter(self)
        self.place()

    def place(self):
        window = self.parentWidget()
        self.move(window.width() - WINDOW_RADIUS if self.right else 0,
                  window.height() - WINDOW_RADIUS if self.bottom else 0)
        self.setVisible(not (window.isMaximized() or window.isFullScreen()))
        self.raise_()

    def eventFilter(self, _window, event):
        # Above widgets added later too
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.ChildAdded,
                            QEvent.Type.WindowStateChange):
            self.place()
        return False

    def paintEvent(self, _event):
        size = 2 * WINDOW_RADIUS
        outside = QPainterPath()
        outside.addRect(QRectF(self.rect()))
        circle = QPainterPath()
        circle.addEllipse(QRectF(-WINDOW_RADIUS if self.right else 0,
                                 -WINDOW_RADIUS if self.bottom else 0, size, size))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        painter.fillPath(outside.subtracted(circle), Qt.GlobalColor.black)
        painter.end()


class FramelessWindow(QObject):
    """Moves `window` by dragging `bar`, resizes it from its edges, and rounds
    its corners."""

    def __init__(self, window, bar):
        super().__init__(window)
        self.window = window
        self.bar = bar
        self._cursor_set = False
        window.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.windows_frame = None
        self.corners = []
        if uses_windows_frame():
            from .windows_frame import WindowsFrame
            self.windows_frame = WindowsFrame()
            QApplication.instance().installNativeEventFilter(self.windows_frame)
        else:
            window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.corners = [WindowCorner(window, right, bottom)
                            for right in (False, True) for bottom in (False, True)]
        bar.installEventFilter(self)
        # Every widget's mouse moves pass through application filters, even
        # those not tracking the mouse, so the edges work over any content
        app = QApplication.instance()
        app.installEventFilter(self)
        # Left in place, the filter is called while Python is shutting down
        # and its objects are half gone, which crashes on exit
        app.aboutToQuit.connect(self.detach)
        window.destroyed.connect(self.detach)

    def detach(self):
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
            if self.windows_frame is not None:
                app.removeNativeEventFilter(self.windows_frame)
                self.windows_frame = None
        if self._cursor_set:
            QApplication.restoreOverrideCursor()
            self._cursor_set = False

    def _edges_at(self, global_pos):
        window = self.window
        if window.isMaximized() or window.isFullScreen():
            return Qt.Edge(0)
        pos = window.mapFromGlobal(global_pos)
        edges = Qt.Edge(0)
        if pos.x() < RESIZE_MARGIN:
            edges |= Qt.Edge.LeftEdge
        elif pos.x() >= window.width() - RESIZE_MARGIN:
            edges |= Qt.Edge.RightEdge
        if pos.y() < RESIZE_MARGIN:
            edges |= Qt.Edge.TopEdge
        elif pos.y() >= window.height() - RESIZE_MARGIN:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _set_cursor(self, edges):
        cursor = EDGE_CURSORS.get(edges)
        if cursor is not None:
            if self._cursor_set:
                QApplication.changeOverrideCursor(cursor)
            else:
                QApplication.setOverrideCursor(cursor)
                self._cursor_set = True
        elif self._cursor_set:
            QApplication.restoreOverrideCursor()
            self._cursor_set = False

    def _in_window(self, watched):
        return isinstance(watched, QWidget) and watched.window() is self.window

    def eventFilter(self, watched, event):
        kind = event.type()
        if (self.windows_frame is not None and watched is self.window
                and kind in (QEvent.Type.Show, QEvent.Type.WindowStateChange)
                and not self.window.isFullScreen()):
            self.windows_frame.apply(int(self.window.winId()))
        if kind == QEvent.Type.MouseMove and self._in_window(watched):
            if not event.buttons():
                self._set_cursor(self._edges_at(event.globalPosition().toPoint()))
        elif kind == QEvent.Type.Leave and watched is self.window:
            self._set_cursor(Qt.Edge(0))
        elif (kind == QEvent.Type.MouseButtonPress and self._in_window(watched)
              and event.button() == Qt.MouseButton.LeftButton):
            edges = self._edges_at(event.globalPosition().toPoint())
            if edges and self.window.windowHandle().startSystemResize(edges):
                self._set_cursor(Qt.Edge(0))
                return True
            # Only presses on the bar's own empty space reach it: buttons
            # and the theme picker take theirs
            if watched is self.bar:
                self.window.windowHandle().startSystemMove()
                return True
        elif (kind == QEvent.Type.MouseButtonDblClick and watched is self.bar
              and event.button() == Qt.MouseButton.LeftButton):
            toggle_maximized(self.window)
            return True
        return False
