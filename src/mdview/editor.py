"""The raw-markdown editor: indentation and wrap-the-selection typing."""

from PyQt6.QtCore import QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QKeySequence, QPainter, QTextCursor
from PyQt6.QtWidgets import QFrame, QPlainTextEdit, QWidget

from .context_menu import show_standard_menu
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


# Space either side of the numbers in the line-number gutter
GUTTER_PADDING = 12


class LineNumberArea(QWidget):
    """The gutter left of the editor text; the editor does the painting."""

    def __init__(self, editor):
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self):
        return QSize(self._editor.line_number_width(), 0)

    def paintEvent(self, event):
        self._editor.paint_line_numbers(event)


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

        self._gutter_bg = QColor('#ffffff')
        self._gutter_fg = QColor('#6e7681')
        self._gutter_current = QColor('#1f1f1f')
        self._line_numbers = LineNumberArea(self)
        self._line_numbers.setFont(self.font())
        self.blockCountChanged.connect(self._update_line_number_width)
        self.updateRequest.connect(self._update_line_numbers)
        self.cursorPositionChanged.connect(self._line_numbers.update)
        self._update_line_number_width()

    def contextMenuEvent(self, event):
        show_standard_menu(self, self.createStandardContextMenu(event.pos()),
                           event.globalPos())

    def _set_font(self, font):
        self.setFont(font)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(' ') * len(INDENT))
        if hasattr(self, '_line_numbers'):
            self._line_numbers.setFont(font)
            self._update_line_number_width()

    # -- Line-number gutter --------------------------------------------------

    def set_gutter_colors(self, background, number, current):
        self._gutter_bg = QColor(background)
        self._gutter_fg = QColor(number)
        self._gutter_current = QColor(current)
        self._line_numbers.update()

    def line_number_width(self):
        digits = max(3, len(str(max(1, self.blockCount()))))
        return self.fontMetrics().horizontalAdvance('9') * digits + GUTTER_PADDING * 2

    def _update_line_number_width(self, _count=0):
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)
        self._place_line_numbers()

    def _update_line_numbers(self, rect, dy):
        if dy:
            self._line_numbers.scroll(0, dy)
        else:
            self._line_numbers.update(0, rect.y(), self._line_numbers.width(), rect.height())

    def _place_line_numbers(self):
        cr = self.contentsRect()
        self._line_numbers.setGeometry(
            QRect(cr.left(), cr.top(), self.line_number_width(), cr.height()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_line_numbers()

    def paint_line_numbers(self, event):
        painter = QPainter(self._line_numbers)
        painter.fillRect(event.rect(), self._gutter_bg)
        painter.setFont(self.font())
        current = self.textCursor().blockNumber()
        width = self._line_numbers.width() - GUTTER_PADDING
        height = self.fontMetrics().height()

        block = self.firstVisibleBlock()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        # Only the blocks inside the repainted strip
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                number = block.blockNumber()
                painter.setPen(self._gutter_current if number == current else self._gutter_fg)
                painter.drawText(0, top, width, height,
                                 Qt.AlignmentFlag.AlignRight, str(number + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())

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
