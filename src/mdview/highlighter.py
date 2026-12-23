"""Syntax highlighting for raw markdown in the built-in editor."""

from PyQt6.QtCore import QRegularExpression
from PyQt6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat

from .theme import theme_colors


class MarkdownHighlighter(QSyntaxHighlighter):
    """Syntax highlighting for raw markdown in the in-app editor."""

    # A backtick fence's info string can't hold a backtick: that is inline code
    FENCE = QRegularExpression(r"^\s{0,3}(`{3,}(?=[^`]*$)|~{3,})(.*)$")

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

        colors = theme_colors(is_dark)
        # VS Code Dark+ / Light+ markdown token colours
        heading = is_dark and '#7fb4e6' or '#800000'
        code = is_dark and '#ce9178' or '#a31515'
        link = is_dark and '#4daafc' or '#005fb8'
        quote = is_dark and '#6a9955' or '#008000'
        marker = is_dark and '#6796e6' or '#0451a5'

        self.rules = [
            (QRegularExpression(r"^\s{0,3}#{4,6}\s.*$"), fmt(heading, bold=True)),
            (QRegularExpression(r"^\s{0,3}###\s.*$"), fmt(colors['h3'], bold=True)),
            (QRegularExpression(r"^\s{0,3}##\s.*$"), fmt(colors['h2'], bold=True)),
            (QRegularExpression(r"^\s{0,3}#\s.*$"), fmt(colors['h1'], bold=True)),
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
        # Fenced blocks run across lines, so carry the open fence between
        # blocks: twice its length, plus one for tildes. Only a fence of the
        # same kind, at least as long and with nothing after it, closes it,
        # so an example fence inside a longer one stays code.
        opened = max(0, self.previousBlockState())
        match = self.FENCE.match(text)
        if match.hasMatch():
            fence = match.captured(1)
            state = 2 * len(fence) + (fence[0] == "~")
            if not opened:
                opened = state
            elif (state % 2 == opened % 2 and state >= opened
                  and not match.captured(2).strip()):
                self.setFormat(0, len(text), self.fence_format)
                self.setCurrentBlockState(0)
                return
        if opened:
            self.setFormat(0, len(text), self.fence_format)
            self.setCurrentBlockState(opened)
            return

        self.setCurrentBlockState(0)
        for pattern, char_format in self.rules:
            matches = pattern.globalMatch(text)
            while matches.hasNext():
                match = matches.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), char_format)
