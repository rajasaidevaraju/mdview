"""A page set again while showing is laid out to its end. Run with PYTHONPATH=src."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from mdview.browser import MarkdownBrowser
from mdview.render import convert_markdown
from mdview.styles import markdown_css
from mdview.theme import theme_colors

LIST = "- one\n- two with `code`\n- three\n\n"
CODE = "```\nfirst\nsecond\n```\n\n"
PROSE = "Some text that is long enough to be a paragraph.\n\n"
ENDING = "## Last\n\nThe final paragraph.\n"


class RerenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def check(self, source):
        colors = theme_colors(True)
        html = convert_markdown(source, markdown_css(colors, True),
                                colors['table_row_even'], colors['code_text'], True)
        browser = MarkdownBrowser()
        self.addCleanup(browser.deleteLater)
        browser.apply_marker_color(colors['accent'], colors['text_muted'])
        browser.resize(900, 600)
        browser.show()
        heights = []
        for _ in range(3):
            browser.setHtml(html)
            self.app.processEvents()
            document = browser.document()
            heights.append(document.size().height())
            block = document.begin()
            while block.isValid():
                self.assertGreater(block.layout().lineCount(), 0, block.text())
                block = block.next()
        self.assertEqual(len(set(heights)), 1, heights)

    def test_text_after_a_list(self):
        self.check((PROSE + LIST) * 20 + ENDING)

    def test_text_after_a_code_block(self):
        self.check((PROSE + CODE) * 20 + ENDING)

    def test_text_after_both(self):
        self.check((PROSE + CODE + LIST) * 20 + ENDING)


if __name__ == "__main__":
    unittest.main()
