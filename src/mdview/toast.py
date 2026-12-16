"""Brief note shown over a widget, e.g. after copying something.

Drawn by hand rather than with a style sheet, so it can carry a soft shadow
and fade as one piece: it reads as a small floating card from the same
family as the app's menus and tooltips, in the current theme's colours.
"""

from PyQt6.QtCore import (QEasingCurve, QPoint, QRectF, Qt, QTimer,
                          QVariantAnimation)
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath
from PyQt6.QtWidgets import QWidget

from .floating import SHADOW, paint_shadow, window_theme
from .fonts import ui_family
from .icons import svg_pixmap

RADIUS = 8
PAD_X, PAD_Y = 12, 7
ICON_SIZE = 14
ICON_GAP = 7
# How far the card rises while it fades in
RISE = 4
FADE_IN_MS, HOLD_MS, FADE_OUT_MS = 140, 1100, 260


class Toast(QWidget):
    def __init__(self, parent, label, icon="check"):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        colors, self.is_dark = window_theme(parent)
        self.background = QColor(colors["popup_bg"])
        self.border = QColor(colors["popup_border"])
        self.text_color = QColor(colors["text_main"])
        self.icon = (svg_pixmap(icon, colors["accent_hover" if self.is_dark else "accent"],
                                ICON_SIZE, self.devicePixelRatioF())
                     if icon else None)

        self.font_ = QFont(ui_family())
        self.font_.setPixelSize(12)
        self.font_.setWeight(QFont.Weight.Medium)
        metrics = QFontMetrics(self.font_)
        icon_width = ICON_SIZE + ICON_GAP if self.icon else 0
        # Never wider than the widget it is shown over
        room = max(80, parent.width() - 2 * SHADOW - 2 * PAD_X - icon_width - 8)
        self.label = metrics.elidedText(label, Qt.TextElideMode.ElideMiddle, room)
        text_width = metrics.horizontalAdvance(self.label)
        card_height = max(metrics.height(), ICON_SIZE) + 2 * PAD_Y
        self.resize(text_width + icon_width + 2 * PAD_X + 2 * SHADOW,
                    card_height + 2 * SHADOW)

        self.opacity = 0.0
        self.rise = RISE

    def card_rect(self):
        return QRectF(SHADOW, SHADOW - 1 + self.rise,
                      self.width() - 2 * SHADOW, self.height() - 2 * SHADOW)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self.opacity)
        card = self.card_rect()

        paint_shadow(painter, card, RADIUS, self.is_dark)

        path = QPainterPath()
        path.addRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)
        painter.setBrush(self.background)
        painter.setPen(self.border)
        painter.drawPath(path)

        x = card.left() + PAD_X
        if self.icon is not None:
            top = card.top() + (card.height() - ICON_SIZE) / 2
            painter.drawPixmap(QPoint(int(x), round(top)), self.icon)
            x += ICON_SIZE + ICON_GAP
        painter.setFont(self.font_)
        painter.setPen(self.text_color)
        text_rect = QRectF(x, card.top(), card.right() - x - PAD_X, card.height())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter
                         | Qt.AlignmentFlag.AlignLeft, self.label)
        painter.end()

    def _set_progress(self, value, rising):
        self.opacity = value
        if rising:
            self.rise = RISE * (1 - value)
        self.update()

    def play(self):
        self.show()
        self.raise_()
        fade_in = QVariantAnimation(self)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)
        fade_in.setDuration(FADE_IN_MS)
        fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        fade_in.valueChanged.connect(lambda v: self._set_progress(v, True))

        fade_out = QVariantAnimation(self)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.0)
        fade_out.setDuration(FADE_OUT_MS)
        fade_out.setEasingCurve(QEasingCurve.Type.InCubic)
        fade_out.valueChanged.connect(lambda v: self._set_progress(v, False))
        fade_out.finished.connect(self.deleteLater)

        # Parented to the toast: a parent torn down first (tab closed) takes
        # the timer with it, instead of firing on a deleted animation
        hold = QTimer(self)
        hold.setSingleShot(True)
        hold.timeout.connect(fade_out.start)
        fade_in.finished.connect(lambda: hold.start(HOLD_MS))
        fade_in.start()


def show_toast(parent, label, pos, below=False, icon="check"):
    """Show `label` near `pos` (in `parent`'s coordinates), then fade it out.

    The toast sits just above `pos`, or just below it with `below`, and is
    kept inside `parent`'s bounds. A newer toast replaces one still showing
    in the same widget rather than stacking on top of it.
    """
    for previous in parent.findChildren(Toast, options=Qt.FindChildOption.FindDirectChildrenOnly):
        previous.hide()
        previous.deleteLater()
    toast = Toast(parent, label, icon)

    # Place the card itself; the shadow margin may spill past the edges
    card_w, card_h = toast.width() - 2 * SHADOW, toast.height() - 2 * SHADOW
    x = max(4, min(pos.x() + 12, parent.width() - card_w - 4))
    if below:
        y = min(pos.y() + 8, parent.height() - card_h - 4)
    else:
        y = max(pos.y() - card_h - 8, 4)
    toast.move(x - SHADOW, y - SHADOW)
    toast.play()
    return toast
