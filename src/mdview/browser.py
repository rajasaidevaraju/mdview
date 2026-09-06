"""The rendered-markdown view, with click-to-copy for inline code."""

from PyQt6.QtCore import Qt, QPropertyAnimation, QTimer
from PyQt6.QtGui import QColor, QIcon, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (QApplication, QGraphicsOpacityEffect, QLabel,
                             QTextBrowser, QTextEdit)

from .context_menu import ContextMenu


class MarkdownBrowser(QTextBrowser):
    def __init__(self, file_path=None):
        super().__init__()
        self.file_path = file_path
        self.rendered = False
        self.mtime = None
        self._press_pos = None
        self._hover_frag = None
        self.code_hover_color = "#007acc"

    def contextMenuEvent(self, event):
        standard = self.createStandardContextMenu(event.pos())
        for action in standard.actions():
            action.setIcon(QIcon())
        menu = ContextMenu(self)
        menu.addActions(standard.actions())
        menu.exec(event.globalPos())
        standard.deleteLater()

    def mouseMoveEvent(self, event):
        # The base class resets the cursor (I-beam / hand over links) on
        # every move, so re-apply the pointer when hovering copyable code
        super().mouseMoveEvent(event)
        if not event.buttons():
            viewport = self.viewport()
            if viewport is None:
                return
            pos = event.position().toPoint()
            frag = self._inline_code_at(pos)
            self._set_code_highlight(frag)
            if frag is not None:
                viewport.setCursor(Qt.CursorShape.PointingHandCursor)
            elif not self.anchorAt(pos):
                # Links keep the hand cursor set by the base class
                viewport.setCursor(Qt.CursorShape.IBeamCursor)

    def leaveEvent(self, event):
        self._set_code_highlight(None)
        super().leaveEvent(event)

    def _set_code_highlight(self, frag):
        # Highlight the hovered inline-code span so it's clear which
        # one a click will copy
        if frag is None:
            if self._hover_frag is not None:
                self.setExtraSelections([])
                self._hover_frag = None
            return
        key = (frag.position(), frag.length())
        if key == self._hover_frag:
            return
        self._hover_frag = key
        cursor = self.textCursor()
        cursor.setPosition(frag.position())
        cursor.setPosition(frag.position() + frag.length(), QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(self.code_hover_color))
        fmt.setForeground(QColor("#ffffff"))
        selection = QTextEdit.ExtraSelection()
        selection.cursor = cursor
        selection.format = fmt
        self.setExtraSelections([selection])

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        # Copy inline code on a plain click (not a drag-selection)
        if (event.button() == Qt.MouseButton.LeftButton
                and self._press_pos is not None
                and (event.position().toPoint() - self._press_pos).manhattanLength() < 4
                and not self.textCursor().hasSelection()):
            frag = self._inline_code_at(event.position().toPoint())
            clipboard = QApplication.clipboard()
            if frag is not None and clipboard is not None:
                clipboard.setText(frag.text())
                self._show_copied_toast(event.position().toPoint())
        self._press_pos = None

    def _inline_code_at(self, pos):
        cursor = self.cursorForPosition(pos)
        block = cursor.block()
        # <pre> blocks (fenced code) render with non-breakable lines —
        # only inline code inside normal paragraphs should click-copy
        if block.blockFormat().nonBreakableLines():
            return None
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.contains(cursor.position()) or frag.contains(cursor.position() - 1):
                fmt = frag.charFormat()
                if fmt.isAnchor():
                    return None
                # Inline code is monospace with a char-level background;
                # fenced code blocks carry their background on the block,
                # so they don't match here
                families = [str(f).lower() for f in (fmt.fontFamilies() or [])]
                is_mono = any('consolas' in f or 'mono' in f or 'fira' in f for f in families)
                if is_mono and fmt.background().style() != Qt.BrushStyle.NoBrush:
                    return frag
                return None
            it += 1
        return None

    def _show_copied_toast(self, pos):
        viewport = self.viewport()
        if viewport is None:
            return
        toast = QLabel("Copied!", viewport)
        toast.setStyleSheet("""
            background-color: #323232;
            color: #ffffff;
            border-radius: 6px;
            padding: 4px 10px;
            font-size: 12px;
            font-weight: bold;
        """)
        toast.adjustSize()
        x = min(max(pos.x() + 12, 0), viewport.width() - toast.width() - 4)
        y = max(pos.y() - toast.height() - 8, 4)
        toast.move(x, y)
        toast.show()

        effect = QGraphicsOpacityEffect(toast)
        toast.setGraphicsEffect(effect)
        fade = QPropertyAnimation(effect, b"opacity", toast)
        fade.setStartValue(1.0)
        fade.setEndValue(0.0)
        fade.setDuration(400)
        fade.finished.connect(toast.deleteLater)
        QTimer.singleShot(800, fade.start)
