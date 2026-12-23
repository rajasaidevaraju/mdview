"""What has the focus as the window opens. Run with PYTHONPATH=src."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton

from mdview.window import MarkdownViewer


class StartFocusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        (self.folder / "a.md").write_text("# A")
        self.focused = []

    def open(self, **options):
        settings = QSettings(str(self.folder / "s.ini"), QSettings.Format.IniFormat)
        with patch("mdview.window.QSettings", return_value=settings):
            window = MarkdownViewer(load_after_paint=True, **options)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)

        def note(_old, new):
            self.focused.append(new)
        self.app.focusChanged.connect(note)
        self.addCleanup(self.app.focusChanged.disconnect, note)
        window.show()
        window.activateWindow()
        self.assertTrue(QTest.qWaitForWindowActive(window))
        QTest.qWait(300)
        self.assertFalse([w for w in self.focused if isinstance(w, QPushButton)])
        return window

    def test_the_explorer_has_it_in_a_folder(self):
        window = self.open(docs_path=str(self.folder))
        self.assertIs(window.focusWidget(), window.explorer.tree)

    def test_the_document_has_it_on_its_own(self):
        window = self.open(single_file=str(self.folder / "a.md"))
        self.assertIs(window.focusWidget(), window.current_view())

    def test_the_explorer_gets_it_from_the_welcome_page(self):
        window = self.open()
        window.welcome.button.setFocus()
        window.open_folder(str(self.folder))
        self.assertIs(window.focusWidget(), window.explorer.tree)


if __name__ == "__main__":
    unittest.main()
