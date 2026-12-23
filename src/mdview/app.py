"""Application entry point: opens the given files, or the docs folder."""

import os
import sys
import traceback

from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

from .fonts import UI_POINT_SIZE, load_fonts, ui_family
from .window import MarkdownViewer

try:
    from setproctitle import setproctitle
    setproctitle("MdView")
except ImportError:
    pass

DOCS_PATH_KEY = "docs_path"


def report_error(kind, value, tb):
    """Print an error raised in a Qt callback, and keep the app running.

    With Python's own hook in place PyQt6 aborts the whole app on any such
    error, taking unsaved edits with it.
    """
    traceback.print_exception(kind, value, tb)


def saved_docs_folder(settings):
    """The folder picked earlier, and whether it has gone missing since.

    Returns (path, missing): a usable path, or None with the remembered path
    in `missing` (None too on first launch) so the welcome page can say so.
    """
    saved = settings.value(DOCS_PATH_KEY)
    if saved and os.path.isdir(saved):
        return saved, None
    return None, saved or None


def main():
    sys.excepthook = report_error
    if sys.platform == "win32":
        # Otherwise the taskbar files the window under Python, with its icon
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("mdview")
    app = QApplication(sys.argv)
    app.setApplicationName("mdview")
    app.setDesktopFileName("mdview")

    # Before any widget exists: a font set afterwards leaves already-built
    # widgets on the old one
    load_fonts()
    app.setFont(QFont(ui_family(), UI_POINT_SIZE))

    # Files given on the command line (say, a .md double-clicked in the file
    # manager) each open on their own, without tabs
    files = [os.path.abspath(a) for a in sys.argv[1:] if os.path.isfile(a)]
    if files:
        viewers = [MarkdownViewer(single_file=f, load_after_paint=True) for f in files]
        for viewer in viewers:
            viewer.show()
        sys.exit(app.exec())

    # A folder given on the command line is used for this run only;
    # otherwise the one picked earlier, or none yet: the window then shows a
    # welcome page that asks for one
    missing = None
    if len(sys.argv) > 1:
        docs_path = os.path.abspath(sys.argv[1])
    else:
        docs_path, missing = saved_docs_folder(QSettings("Niruthi", "MdView"))
    if docs_path:
        print(f"Loading docs from: {docs_path}")

    viewer = MarkdownViewer(docs_path, missing, load_after_paint=True)
    viewer.show()

    sys.exit(app.exec())
