"""Fenced code blocks in the preview. Run with PYTHONPATH=src."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from mdview.browser import MarkdownBrowser
from mdview.code_blocks import is_assignment_block, parse_assignment
from mdview.render import convert_markdown
from mdview.styles import markdown_css
from mdview.theme import theme_colors


def render(source):
    return convert_markdown(source, "", "#000", "#000")


class CodeBlockTests(unittest.TestCase):
    def test_no_empty_line_after_the_code(self):
        # Qt's rich text draws a trailing newline as a blank last line
        body = render("```python\nx = 1\n```\n")
        self.assertNotIn("\n</code></pre>", body)
        self.assertIn("1</span></code></pre>", body)

    def test_env_reads_as_key_value_lines(self):
        body = render('```env\nAPI_KEY="abc"\n# a comment\n```\n')
        self.assertIn('<span class="nv">API_KEY</span>', body)
        self.assertIn('<span class="c1"># a comment</span>', body)

    def test_unknown_language_is_not_guessed(self):
        body = render("```\n# not a heading\n```\n")
        self.assertIn("<code># not a heading</code>", body)

    def test_env_fence_quoted_in_another_block_stays_as_written(self):
        body = render("````md\n```env\nX=1\n```\n````\n")
        self.assertIn("```env", body)
        self.assertNotIn("```bash", body)


class AssignmentTests(unittest.TestCase):
    def test_key_and_value(self):
        line = parse_assignment('API_KEY="abc 123"  # the key')
        self.assertEqual((line.key, line.value), ("API_KEY", "abc 123"))
        self.assertEqual(('API_KEY="abc 123"  # the key')[line.value_start:line.value_end],
                         '"abc 123"')

    def test_unquoted_value_stops_at_a_comment(self):
        self.assertEqual(parse_assignment("export PORT=8080 # http").value, "8080")
        self.assertEqual(parse_assignment("URL=http://x/#anchor").value, "http://x/#anchor")
        self.assertEqual(parse_assignment("EMPTY=").value, "")

    def test_which_blocks_are_assignments(self):
        self.assertTrue(is_assignment_block(["# settings", "A=1", "", "B='2'"]))
        self.assertFalse(is_assignment_block(["A=1", "echo $A"]))
        self.assertFalse(is_assignment_block(["# only a comment"]))
        self.assertFalse(is_assignment_block(["x = 1", "y = 2"]))


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def show(self, source):
        colors = theme_colors(False)
        browser = MarkdownBrowser()
        self.addCleanup(browser.deleteLater)
        browser.resize(700, 500)
        browser.show()
        browser.setHtml(convert_markdown(source, markdown_css(colors, False),
                                         colors['table_row_even'], colors['code_text']))
        QApplication.processEvents()
        return browser

    def point_at(self, browser, block_number, offset):
        block = browser.document().findBlockByNumber(block_number)
        cursor = QTextCursor(block)
        cursor.setPosition(block.position() + offset)
        rect = browser.cursorRect(cursor)
        return rect.center() + rect.center().__class__(3, 0)

    def click(self, browser, pos):
        QApplication.clipboard().clear()
        QTest.mouseClick(browser.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        return QApplication.clipboard().text()

    def test_blocks_get_padded_boxes(self):
        browser = self.show("Text\n\n```\none\ntwo\n```\n```\nthree\n```\n")
        self.assertEqual([(c.first, c.last) for c in browser._code_blocks], [(1, 2), (3, 3)])
        first, second = browser.code_rects()
        block = browser.document().findBlockByNumber(1)
        text = browser.document().documentLayout().blockBoundingRect(block)
        self.assertEqual(text.top() - first.top(), 14)
        self.assertGreater(second.top(), first.bottom())   # apart, not touching

    def test_a_wrapped_line_stays_inside_its_box(self):
        browser = self.show("```bash\n" + "word " * 60 + "\n```\n")
        block = browser.document().findBlockByNumber(browser._code_blocks[0].first)
        layout = block.layout()
        self.assertGreater(layout.lineCount(), 1)
        box = browser.code_rects()[0]
        for i in range(layout.lineCount()):
            line = layout.lineAt(i)
            left = layout.position().x() + line.x()
            self.assertEqual(left - box.left(), 14)
            self.assertLessEqual(left + line.width(), box.right() - 14 + 0.5)
            self.assertEqual(box.right() - (left + line.width()), 14)

    def test_clicking_a_key_or_value_copies_it(self):
        browser = self.show('```env\nAPI_KEY="abc"\nPORT=80\n```\n')
        first = browser._code_blocks[0].first
        self.assertEqual(self.click(browser, self.point_at(browser, first, 1)), "API_KEY")
        self.assertEqual(self.click(browser, self.point_at(browser, first, 10)), "abc")
        self.assertEqual(self.click(browser, self.point_at(browser, first + 1, 6)), "80")

    def test_clicking_past_the_end_of_a_line_copies_the_line(self):
        browser = self.show("```env\nPORT=80\n```\n")
        first = browser._code_blocks[0].first
        pos = self.point_at(browser, first, 7)
        pos.setX(pos.x() + 80)
        self.assertEqual(self.click(browser, pos), "PORT=80")

    def test_the_copy_button_copies_the_whole_block(self):
        browser = self.show("```python\nx = 1\ny = 2\n```\n")
        button = browser._copy_button_rect(0).center().toPoint()
        self.assertEqual(self.click(browser, button), "x = 1\ny = 2")

    def test_other_code_has_no_click_to_copy_lines(self):
        browser = self.show("```python\nx = 1\n```\n")
        self.assertIsNone(browser._copy_target_at(self.point_at(browser, 0, 1)))


if __name__ == "__main__":
    unittest.main()
