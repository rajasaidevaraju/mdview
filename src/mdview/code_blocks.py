"""Fenced code blocks in the preview: where they are, and what to copy.

Qt's rich text lays a <pre> out as one text block per line, with the
background on each line and no padding or rounded corners. The preview finds
the lines of each fenced block here, pads them with block margins and paints
the box behind them itself.
"""

import re
from dataclasses import dataclass

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QTextBlockFormat, QTextCursor, QTextFormat

# Space between a code block's box and its text, on every side
CODE_PADDING = 14
CODE_RADIUS = 8

# A line of a .env file: KEY=value, perhaps after `export`. No space before
# the =, as in a .env file, so `x = 1` in a program's code is not one
ASSIGNMENT = re.compile(r"^(\s*(?:export\s+)?)([A-Za-z_][A-Za-z0-9_.\-]*)(=\s*)(.*?)\s*$")


@dataclass
class CodeBlock:
    first: int          # block numbers of its first and last lines
    last: int
    background: QColor
    # Every line is KEY=value or a comment: keys and values copy on their own
    assignments: bool


@dataclass
class Assignment:
    """One KEY=value line, as offsets into the line's text."""
    key_start: int
    key_end: int
    value_start: int
    value_end: int
    key: str
    value: str          # what copying the value gives: no quotes, no comment


def line_text(block):
    """A line as it should be copied: Qt pads some with a space, and shows
    a <pre>'s spaces as no-break spaces."""
    return block.text().replace("\u00a0", " ").rstrip()


def parse_assignment(text):
    """The parts of a KEY=value line, or None for any other line."""
    match = ASSIGNMENT.match(text)
    if match is None:
        return None
    key_start = match.end(1)
    key_end = match.end(2)
    value_start = match.end(3)
    raw = match.group(4)
    value = raw
    if len(raw) >= 2 and raw[0] in "\"'" and raw.find(raw[0], 1) > 0:
        # A quoted value ends at its closing quote; a comment may follow
        close = raw.find(raw[0], 1)
        raw = raw[:close + 1]
        value = raw[1:-1]
    else:
        # Unquoted, a # after a space starts a comment
        comment = re.search(r"\s#", raw)
        if comment:
            raw = raw[:comment.start()]
        raw = raw.rstrip()
        value = raw
    return Assignment(key_start, key_end, value_start, value_start + len(raw),
                      match.group(2), value)


def is_assignment_block(lines):
    """Whether every line is KEY=value, a # comment or blank, with at least
    one KEY=value."""
    found = False
    for text in lines:
        stripped = text.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if parse_assignment(text) is None:
            return False
        found = True
    return found


def _is_code_line(block):
    """A line of a <pre>: it has a background, and its text carries the
    letter-spacing marker markdown_css sets on `pre code`."""
    if block.blockFormat().background().style() == Qt.BrushStyle.NoBrush:
        return None
    it = block.begin()
    while not it.atEnd():
        if it.fragment().charFormat().hasProperty(QTextFormat.Property.FontLetterSpacing):
            return True
        it += 1
    # A blank line shows no text to carry the marker
    return False if block.length() <= 1 else None


def find_code_blocks(document):
    """Every fenced code block in the document, as CodeBlock."""
    blocks = []
    run = []
    marked = False

    def close():
        nonlocal run, marked
        if run and marked:
            lines = [line_text(b) for b in run]
            blocks.append(CodeBlock(run[0].blockNumber(), run[-1].blockNumber(),
                                    run[0].blockFormat().background().color(),
                                    is_assignment_block(lines)))
        run, marked = [], False

    block = document.begin()
    while block.isValid():
        kind = _is_code_line(block)
        if kind is None:
            close()
        else:
            # The first line of a <pre> carries its top margin, the last its
            # bottom: two blocks in a row stay apart
            if run and (block.blockFormat().topMargin() > 0
                        or run[-1].blockFormat().bottomMargin() > 0):
                close()
            run.append(block)
            marked = marked or kind
        block = block.next()
    close()
    return blocks


def pad_code_blocks(document, blocks):
    """Make room inside each block's box: the box itself is painted, so the
    lines lose their own background."""
    cursor = QTextCursor(document)
    cursor.beginEditBlock()
    previous_last = None
    for code in blocks:
        # Qt collapses the margins between blocks into the larger one, so
        # straight after another code block this one's top margin must
        # clear both paddings to leave the usual gap between the boxes
        after_code = previous_last == code.first - 1
        previous_last = code.last
        for number in range(code.first, code.last + 1):
            block = document.findBlockByNumber(number)
            fmt = QTextBlockFormat(block.blockFormat())
            fmt.clearBackground()
            fmt.setLeftMargin(fmt.leftMargin() + CODE_PADDING)
            fmt.setRightMargin(fmt.rightMargin() + CODE_PADDING)
            if number == code.first:
                fmt.setTopMargin(fmt.topMargin() + CODE_PADDING * (2 if after_code else 1))
            if number == code.last:
                fmt.setBottomMargin(fmt.bottomMargin() + CODE_PADDING)
            cursor.setPosition(block.position())
            cursor.setBlockFormat(fmt)
    cursor.endEditBlock()


def block_text(document, code):
    lines = [line_text(document.findBlockByNumber(n)) for n in range(code.first, code.last + 1)]
    return "\n".join(lines)
