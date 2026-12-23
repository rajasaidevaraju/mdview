"""The toolbar's theme dropdown. Run with PYTHONPATH=src."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from mdview.styles import app_stylesheet
from mdview.theme import theme_colors
from mdview.theme_picker import POPUP_GAP, ThemePicker


class ThemePickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_the_list_fits_below_a_gap_each_time_it_opens(self):
        picker = ThemePicker("Dark")
        self.addCleanup(picker.deleteLater)
        picker.setStyleSheet(app_stylesheet(theme_colors(True), True))
        picker.apply_colors(theme_colors(True), True)
        picker.show()
        view = picker.view()
        for _ in range(2):
            picker.showPopup()
            QTest.qWait(50)
            self.assertEqual(view.y(), POPUP_GAP)
            self.assertTrue(view.window().rect().contains(view.geometry()))
            last = view.visualRect(picker.model().index(picker.count() - 1, 0))
            self.assertLessEqual(last.bottom(), view.viewport().rect().bottom())
            self.assertEqual(view.verticalScrollBar().maximum(), 0)
            picker.hidePopup()


if __name__ == "__main__":
    unittest.main()
