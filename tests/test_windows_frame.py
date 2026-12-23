"""The system's window behaviour on Windows. Run with PYTHONPATH=src."""

import os
import subprocess
import sys
import unittest

# Needs real windows, which the other tests' offscreen platform doesn't have
SCRIPT = """
import ctypes
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMainWindow, QToolBar
from mdview.titlebar import FramelessWindow, toggle_maximized
app = QApplication([])
window = QMainWindow()
bar = QToolBar()
window.addToolBar(bar)
frame = FramelessWindow(window, bar)
window.setGeometry(100, 100, 500, 400)
window.show()
QTest.qWait(300)
before = window.geometry()
assert (before.width(), before.height()) == (500, 400), before
def styled():
    style = ctypes.windll.user32.GetWindowLongW(int(window.winId()), -16)
    return style & 0xC40000 == 0xC40000
assert styled()
toggle_maximized(window)
QTest.qWait(500)
assert window.isMaximized() and styled()
shown = window.screen().availableGeometry()
assert (window.width(), window.height()) == (shown.width(), shown.height()), window.size()
toggle_maximized(window)
QTest.qWait(500)
assert window.geometry() == before, window.geometry()
window.close()
print("ok")
"""


@unittest.skipUnless(os.name == "nt", "for Windows")
class WindowsFrameTests(unittest.TestCase):
    def test_animated_window_keeps_to_the_screen(self):
        env = dict(os.environ, QT_QPA_PLATFORM="windows")
        run = subprocess.run([sys.executable, "-c", SCRIPT], env=env,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual((run.stdout.strip(), run.returncode), ("ok", 0), run.stderr)


if __name__ == "__main__":
    unittest.main()
