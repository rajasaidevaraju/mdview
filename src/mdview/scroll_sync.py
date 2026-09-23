"""Keeping the same passage in view when switching between viewer and editor.

Markdown carries no record of which source line became which rendered
paragraph, so the two are lined up by their text: each rendered block's
opening words are looked for in the source, in order, and each hit pairs a
height in the rendered document with a source line. Positions between two
hits are interpolated.
"""

import re

from PyQt6.QtCore import QPoint
from PyQt6.QtGui import QTextCursor

# Letters and digits only: markup (`**`, `#`, backticks) vanishes on rendering
_WORD = re.compile(r"[^\W_]+")

# Shorter openings ("Yes", a table cell) match too many places to trust
MIN_SNIPPET = 12
SNIPPET = 40


def _normalize(text):
    return "".join(_WORD.findall(text)).lower()


def anchors(browser, source):
    """(rendered y, source line) pairs, rising in both, from top to bottom."""
    lines = source.split("\n")
    normalized, line_of = [], []
    for number, line in enumerate(lines):
        text = _normalize(line)
        normalized.append(text)
        line_of.extend([number] * len(text))
    normalized = "".join(normalized)

    document = browser.document()
    layout = document.documentLayout()
    # Finishes the layout, so every block below has a real position
    height = layout.documentSize().height()

    points = [(0.0, 0)]
    searched = 0
    block = document.begin()
    while block.isValid():
        snippet = _normalize(block.text())[:SNIPPET]
        if len(snippet) >= MIN_SNIPPET:
            found = normalized.find(snippet, searched)
            if found >= 0:
                y = layout.blockBoundingRect(block).top()
                line = line_of[found]
                if y >= points[-1][0] and line >= points[-1][1]:
                    points.append((y, line))
                    searched = found + len(snippet)
        block = block.next()
    points.append((max(height, points[-1][0]), max(len(lines), points[-1][1])))
    return points


def _interpolate(points, value, source, target):
    """Map `value` from one coordinate of `points` to the other."""
    for before, after in zip(points, points[1:]):
        if value <= after[source]:
            span = after[source] - before[source]
            if span <= 0:
                return before[target]
            ratio = (value - before[source]) / span
            return before[target] + ratio * (after[target] - before[target])
    return points[-1][target]


def view_top_line(browser, source):
    """The source line shown at the top edge of the rendered view."""
    points = anchors(browser, source)
    return int(_interpolate(points, browser.verticalScrollBar().value(), 0, 1))


def scroll_view_to_line(browser, source, line, offset=0):
    """Scroll so the rendering of `line` sits `offset` pixels below the top."""
    points = anchors(browser, source)
    y = _interpolate(points, line, 1, 0)
    bar = browser.verticalScrollBar()
    bar.setValue(max(bar.minimum(), min(bar.maximum(), int(y - offset))))


def editor_anchor(editor):
    """The line to keep in view on leaving the editor, and its height on screen.

    That is the line being edited when the cursor is on screen, otherwise the
    top line of whatever the editor has been scrolled to.
    """
    cursor = editor.textCursor()
    if not editor.viewport().rect().contains(editor.cursorRect(cursor).center()):
        cursor = editor.cursorForPosition(QPoint(0, 0))
    block = cursor.block()
    top = editor.blockBoundingGeometry(block).translated(editor.contentOffset()).top()
    return block.blockNumber(), int(top)


def scroll_editor_to_line(editor, line):
    """Put `line` at the top of the editor, with the cursor at its start."""
    document = editor.document()
    block = document.findBlockByNumber(max(0, min(line, document.blockCount() - 1)))
    editor.setTextCursor(QTextCursor(block))
    # The plain-text editor scrolls by laid-out lines, not by blocks
    editor.verticalScrollBar().setValue(block.firstLineNumber())
