"""What the app's floating cards (menus, toasts) share: the theme they take
from their window, and the soft shadow that lifts them off the page."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor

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
