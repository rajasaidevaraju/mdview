"""The pages shown before any document. Run with PYTHONPATH=src."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication, QWidget

from mdview.theme import theme_colors
from mdview.welcome import LoadingPage, WelcomePage


class WelcomeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_pages_are_not_see_through(self):
        # The window itself is, for its round corners
        for page in (WelcomePage(), LoadingPage("logo.svg", "docs")):
            for dark in (False, True):
                with self.subTest(page=type(page).__name__, dark=dark):
                    colors = theme_colors(dark)
                    page.apply_colors(colors, dark)
                    page.resize(600, 500)
                    image = QImage(page.size(), QImage.Format.Format_ARGB32)
                    image.fill(Qt.GlobalColor.transparent)
                    page.render(image, flags=QWidget.RenderFlag.DrawChildren)
                    self.assertEqual(image.pixelColor(5, 5), QColor(colors["bg_tab_pane"]))


if __name__ == "__main__":
    unittest.main()
