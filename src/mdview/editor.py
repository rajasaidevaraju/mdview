"""The raw-markdown editor: indentation and wrap-the-selection typing."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QKeySequence, QTextCursor
from PyQt6.QtWidgets import QFrame, QPlainTextEdit

from .fonts import EDITOR_POINT_SIZE, mono_family
from .zoom import WheelZoom, clamp_points

INDENT = "    "

# Typing one of these with text selected wraps the selection instead of
# replacing it — `code`, "quotes", **bold**, [links] and so on
PAIRS = {
    "`": "`",
    "'": "'",
    '"': '"',
    "*": "*",
    "_": "_",
    "~": "~",
    "(": ")",
    "[": "]",
    "{": "}",
}


class MarkdownEditor(QPlainTextEdit):
    # Emitted when the user zooms here, so the rendered view can follow
    zoom_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        font = QFont(mono_family())
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(EDITOR_POINT_SIZE)
        self._set_font(font)
        self.document().setDocumentMargin(18)
        self.verticalScrollBar().setCursor(Qt.CursorShape.PointingHandCursor)
        self._wheel_zoom = WheelZoom(self, self.zoom_by)

    def _set_font(self, font):
        self.setFont(font)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(' ') * len(INDENT))

    def zoom_offset(self):
        """Points above (or below) the default size, shared with the preview."""
        return self.font().pointSizeF() - EDITOR_POINT_SIZE

    def set_zoom_offset(self, offset):
        points = clamp_points(EDITOR_POINT_SIZE + offset)
        if points != self.font().pointSizeF():
            font = self.font()
            font.setPointSizeF(points)
            self._set_font(font)

    def zoom_by(self, steps):
        before = self.zoom_offset()
        self.set_zoom_offset(before + steps)
        if self.zoom_offset() != before:
            self.zoom_changed.emit()

    def wheelEvent(self, event):
        # Qt only zooms read-only text on Ctrl+wheel; match the preview
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._wheel_zoom.add(event)
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.ZoomIn):
            self.zoom_by(1)
            return
        if event.matches(QKeySequence.StandardKey.ZoomOut):
            self.zoom_by(-1)
            return

        cursor = self.textCursor()

        if event.key() == Qt.Key.Key_Tab:
            if cursor.hasSelection():
                self.shift_lines(dedent=False)
            else:
                cursor.insertText(INDENT)
            return
        if event.key() == Qt.Key.Key_Backtab:
            self.shift_lines(dedent=True)
            return

        closing = PAIRS.get(event.text())
        if closing and cursor.hasSelection():
            self.wrap_selection(event.text(), closing)
            return

        super().keyPressEvent(event)

    def wrap_selection(self, opening, closing):
        cursor = self.textCursor()
        start = cursor.selectionStart()
        # selectedText() uses paragraph separators for newlines
        selected = cursor.selectedText().replace('\u2029', '\n')

        cursor.beginEditBlock()
        cursor.insertText(opening + selected + closing)
        cursor.endEditBlock()

        # Keep the original text selected so wrapping can be repeated,
        # e.g. * then * again for **bold**. Positions come from the cursor:
        # Qt counts UTF-16 units, so len() is short by one per emoji.
        end = cursor.position() - len(closing)
        inner = self.textCursor()
        inner.setPosition(start + len(opening))
        inner.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(inner)

    def shift_lines(self, dedent):
        """Indent or unindent every line the selection touches."""
        cursor = self.textCursor()
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        document = self.document()
        first = document.findBlock(start)
        last = document.findBlock(end)
        # A selection ending at a line start does not include that line
        if end > start and last.position() == end and last != first:
            last = last.previous()

        edit = QTextCursor(document)
        edit.beginEditBlock()
        block = first
        while block.isValid():
            edit.setPosition(block.position())
            if dedent:
                text = block.text()
                if text.startswith('\t'):
                    removed = 1
                else:
                    removed = min(len(text) - len(text.lstrip(' ')), len(INDENT))
                for _ in range(removed):
                    edit.deleteChar()
            else:
                edit.insertText(INDENT)
            if block == last:
                break
            block = block.next()
        edit.endEditBlock()

        # Restore a selection covering the same lines
        selection = self.textCursor()
        selection.setPosition(first.position())
        # length() is in Qt's units and counts the line break, unlike len()
        selection.setPosition(last.position() + last.length() - 1,
                              QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(selection)
