"""Ctrl+wheel zoom that stays responsive on touchpads.

A touchpad sends a stream of tiny wheel events, dozens per swipe. Zooming on
each one re-lays out the whole document every time, which freezes the window
on a large file. Deltas are summed instead, and the zoom is applied at most
once per interval, in whole steps.
"""

from PyQt6.QtCore import QTimer

# One notch of a mouse wheel, in eighths of a degree
WHEEL_NOTCH = 120
# How often a burst of wheel events turns into at most one relayout
APPLY_INTERVAL_MS = 60

MIN_POINTS = 6.0
MAX_POINTS = 72.0


def clamp_points(points):
    return max(MIN_POINTS, min(MAX_POINTS, points))


class WheelZoom:
    """Collects Ctrl+wheel deltas and calls apply(steps) when they add up."""

    def __init__(self, parent, apply):
        self._apply = apply
        self._delta = 0
        self._timer = QTimer(parent)
        self._timer.setSingleShot(True)
        self._timer.setInterval(APPLY_INTERVAL_MS)
        self._timer.timeout.connect(self._flush)

    def add(self, event):
        self._delta += event.angleDelta().y()
        # Right after a zoom, let the rest of the burst gather until the
        # timer fires; otherwise apply at once so the zoom feels immediate
        if not self._timer.isActive():
            self._flush()

    def _flush(self):
        steps = int(self._delta / WHEEL_NOTCH)
        if steps:
            self._delta -= steps * WHEEL_NOTCH
            self._apply(steps)
            self._timer.start()
