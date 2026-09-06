"""Application entry point: parses the docs path and opens the window."""

import os
import sys

from PyQt6.QtWidgets import QApplication

from .window import MarkdownViewer

try:
    from setproctitle import setproctitle
    setproctitle("MdView")
except ImportError:
    pass


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("mdview")
    app.setDesktopFileName("mdview")

    # Use the first argument if provided, else default to 'docs' in the CWD
    docs_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.getcwd(), "docs")
    docs_path = os.path.abspath(docs_path)
    print(f"Loading docs from: {docs_path}")

    viewer = MarkdownViewer(docs_path)
    viewer.show()

    sys.exit(app.exec())
