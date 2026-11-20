"""Brief fading note shown over a widget, e.g. after copying something."""

from PyQt6.QtCore import QPropertyAnimation, QTimer
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QLabel


def show_toast(parent, label, pos, below=False):
    """Show `label` near `pos` (in `parent`'s coordinates), then fade it out.

    The toast sits just above `pos`, or just below it with `below`, and is
    kept inside `parent`'s bounds.
    """
    toast = QLabel(label, parent)
    toast.setStyleSheet("""
        background-color: #323232;
        color: #ffffff;
        border-radius: 6px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: bold;
    """)
    toast.adjustSize()
    x = max(4, min(pos.x() + 12, parent.width() - toast.width() - 4))
    if below:
        y = min(pos.y() + 8, parent.height() - toast.height() - 4)
    else:
        y = max(pos.y() - toast.height() - 8, 4)
    toast.move(x, y)
    toast.raise_()
    toast.show()

    effect = QGraphicsOpacityEffect(toast)
    toast.setGraphicsEffect(effect)
    fade = QPropertyAnimation(effect, b"opacity", toast)
    fade.setStartValue(1.0)
    fade.setEndValue(0.0)
    fade.setDuration(400)
    fade.finished.connect(toast.deleteLater)
    # Parented to the toast: a parent torn down first (tab closed) takes
    # the timer with it, instead of firing on a deleted animation
    hold = QTimer(toast)
    hold.setSingleShot(True)
    hold.timeout.connect(fade.start)
    hold.start(800)
    return toast
