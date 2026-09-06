"""Syntax highlighting for raw markdown in the built-in editor."""

from PyQt6.QtCore import QRegularExpression
from PyQt6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat


class MarkdownHighlighter(QSyntaxHighlighter):
    """Syntax highlighting for raw markdown in the in-app editor."""

    FENCE = QRegularExpression(r"^\s{0,3}(```|~~~)")

    def __init__(self, document, is_dark=True):
        super().__init__(document)
        self.set_theme(is_dark)

    def set_theme(self, is_dark):
        def fmt(color=None, bold=False, italic=False):
            f = QTextCharFormat()
            if color:
                f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Weight.Bold)
            if italic:
                f.setFontItalic(True)
            return f

        heading = is_dark and '#569cd6' or '#0033bb'
        code = is_dark and '#4ec9b0' or '#476582'
        link = is_dark and '#dcdcaa' or '#006699'
        quote = is_dark and '#999999' or '#5d6d7e'
        marker = is_dark and '#c586c0' or '#a626a4'

        self.rules = [
            (QRegularExpression(r"^\s{0,3}#{1,6}\s.*$"), fmt(heading, bold=True)),
            (QRegularExpression(r"^\s*>.*$"), fmt(quote, italic=True)),
            (QRegularExpression(r"^\s*(?:[-*+]|\d+[.)])\s"), fmt(marker, bold=True)),
            (QRegularExpression(r"^\s*(?:-{3,}|\*{3,}|={3,})\s*$"), fmt(marker)),
            (QRegularExpression(r"\*\*[^*]+\*\*|__[^_]+__"), fmt(bold=True)),
            (QRegularExpression(r"(?<![*\w])\*[^*\n]+\*(?!\*)"), fmt(italic=True)),
            (QRegularExpression(r"`[^`\n]+`"), fmt(code)),
            (QRegularExpression(r"\[[^\]]*\]\([^)\s]*\)"), fmt(link)),
            (QRegularExpression(r"\|"), fmt(marker)),
        ]
        self.fence_format = fmt(code)
        self.rehighlight()

    def highlightBlock(self, text):
        # Fenced blocks run across lines, so carry the state between blocks
        in_fence = self.previousBlockState() == 1
        if self.FENCE.match(text).hasMatch():
            self.setFormat(0, len(text), self.fence_format)
            self.setCurrentBlockState(0 if in_fence else 1)
            return
        if in_fence:
            self.setFormat(0, len(text), self.fence_format)
            self.setCurrentBlockState(1)
            return

        self.setCurrentBlockState(0)
        for pattern, char_format in self.rules:
            matches = pattern.globalMatch(text)
            while matches.hasNext():
                match = matches.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), char_format)
