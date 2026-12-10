import os
import unittest
from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from mdview.browser import MarkdownBrowser
from mdview.mermaid import render_diagram
from mdview.render import convert_markdown


def preview(source, dark=False):
    return convert_markdown(source, "", "", "", dark)


class MermaidTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_only_complete_mermaid_fences_are_rendered(self):
        example = "````md\n```mermaid\ngraph TD\n```\n````"
        self.assertNotIn("data-mdview-mermaid", preview(example))
        self.assertNotIn("data-mdview-mermaid", preview("```mermaid\ngraph TD"))
        self.assertIn('<pre data-mdview-mermaid="dark">graph TD',
                      preview("~~~mermaid\ngraph TD\n~~~", dark=True))

    def test_stale_render_and_source_fallback(self):
        old = Future()
        old.set_running_or_notify_cancel()
        current = Future()
        browser = MarkdownBrowser()
        with patch("mdview.mermaid.worker.submit", side_effect=[old, current]):
            browser.setHtml(preview("```mermaid\nold\n```"))
            browser.setHtml(preview("```mermaid\n<current>\n```"))
        old.set_exception(ValueError("stale error"))
        current.set_exception(ValueError("syntax error"))
        self.app.processEvents()
        self.assertEqual(browser.toPlainText(), "syntax error\n<current>")

    def test_cache_reuse_and_theme(self):
        def run(args, **kwargs):
            Path(args[args.index("-o") + 1]).write_bytes(b"example")
            return unittest.mock.Mock(returncode=0)

        with TemporaryDirectory() as cache, \
                patch("mdview.mermaid.QStandardPaths.writableLocation", return_value=cache), \
                patch("mdview.mermaid.shutil.which", return_value="/bin/mmdc"), \
                patch("mdview.mermaid.subprocess.run", side_effect=run) as cli:
            light = render_diagram("graph TD", "default")
            self.assertEqual(light, render_diagram("graph TD", "default"))
            self.assertNotEqual(light, render_diagram("graph TD", "dark"))
            self.assertEqual(cli.call_count, 2)
