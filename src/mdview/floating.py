"""What the app's floating cards (menus, toasts) share: the theme they take
from their window, and the soft shadow that lifts them off the page."""

from PyQt6.QtCore import QEvent, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from .theme import is_system_dark, theme_colors

# Room around a card for its shadow
SHADOW = 10


def window_theme(widget):
    """The colours and darkness of the window `widget` sits in."""
    window = widget.window() if widget is not None else None
    colors = getattr(window, "colors", None)
    if colors is None:
        is_dark = is_system_dark()
        return theme_colors(is_dark), is_dark
    return colors, getattr(window, "is_dark", True)


def paint_shadow(painter, card, radius, is_dark, spread=SHADOW):
    """Rings of falling opacity around `card`, dropped a little below it."""
    strength = 46 if is_dark else 20
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    for i in range(spread, 0, -1):
        ring = card.adjusted(-i, -i + 2, i, i + 2)
        painter.setBrush(QColor(0, 0, 0, int(strength * (1 - i / spread) ** 2)))
        painter.drawRoundedRect(ring, radius + i, radius + i)
    painter.restore()


class SheetCorner(QWidget):
    """Rounds off the top left corner of `sheet`, over whatever is in it.

    A style sheet's border-radius rounds only a widget's own background, and
    the document inside would still fill the corner."""

    RADIUS = 10

    def __init__(self, sheet):
        super().__init__(sheet)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedSize(self.RADIUS, self.RADIUS)
        self.chrome = self.line = QColor(0, 0, 0, 0)
        sheet.installEventFilter(self)

    def apply_colors(self, colors):
        self.chrome, self.line = QColor(colors['bg_main']), QColor(colors['border'])
        self.update()

    def eventFilter(self, _sheet, event):
        # Above widgets added or shown later
        if event.type() in (QEvent.Type.ChildAdded, QEvent.Type.Resize, QEvent.Type.Show):
            self.raise_()
        return False

    def paintEvent(self, _event):
        size = 2 * self.RADIUS
        outside = QPainterPath()
        outside.addRect(QRectF(self.rect()))
        sheet = QPainterPath()
        sheet.addRoundedRect(QRectF(0, 0, 2 * size, 2 * size), self.RADIUS, self.RADIUS)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillPath(outside.subtracted(sheet), self.chrome)
        painter.setPen(QPen(self.line, 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(QRectF(0.5, 0.5, size - 1, size - 1), 90 * 16, 90 * 16)
        painter.end()
