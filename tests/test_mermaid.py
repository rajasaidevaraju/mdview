import os
import unittest
from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from PyQt6.QtCore import QPoint, Qt

from mdview.browser import DIAGRAM_SOURCE, MarkdownBrowser
from mdview.fonts import DOCUMENT_POINT_SIZE
from mdview.mermaid import render_diagram
from mdview.render import convert_markdown


def preview(source, dark=False):
    return convert_markdown(source, "", "", "", dark)


def diagram_svg(width, height, fill="red"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="100%" '
            f'viewBox="0 0 {width} {height}">'
            f'<rect width="{width}" height="{height}" fill="{fill}"/></svg>')


def loaded(width, height, fill="red", name="diagram.svg"):
    """A finished diagram job, as the worker hands it to the browser."""
    from mdview.mermaid import Diagram, draw_image
    svg = diagram_svg(width, height, fill)
    done = Future()
    done.set_result(Diagram(Path(name), svg, width, height, draw_image(svg, 1)))
    return done


def pump(app, until, seconds=5):
    import time
    deadline = time.time() + seconds
    while not until() and time.time() < deadline:
        app.processEvents()
        time.sleep(0.01)
    return until()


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
        from mdview import mermaid

        with TemporaryDirectory() as cache, \
                patch("mdview.mermaid.QStandardPaths.writableLocation", return_value=cache), \
                patch("mdview.mermaid.render_svg", wraps=mermaid.render_svg) as layout:
            light = render_diagram("graph TD\n  A --> B", "default")
            self.assertEqual(light.suffix, ".svg")
            self.assertGreater(mermaid.natural_size(light.read_text())[0], 0)
            self.assertEqual(light, render_diagram("graph TD\n  A --> B", "default"))
            self.assertNotEqual(light, render_diagram("graph TD\n  A --> B", "dark"))
            self.assertEqual(layout.call_count, 2)

    def test_render_styles_labels_and_keeps_angle_brackets(self):
        from mdview.mermaid import render_svg
        svg = render_svg('flowchart TD\n  a["at #60;mount#62;/#60;app#62;"] -->|token| b(Rounded)',
                         "dark")
        self.assertNotIn("foreignObject", svg)  # Plain SVG text, drawable without a browser
        self.assertIn("&lt;mount&gt;/&lt;app&gt;", svg)
        self.assertNotIn("#60;", svg)
        self.assertIn('rx="6"', svg)
        self.assertIn('class="background" style="fill:#1f1f1f;opacity:1"', svg)

    def test_front_matter_and_mermaid_label_escapes(self):
        from xml.etree import ElementTree
        from mdview.mermaid import render_svg

        source = ('---\ntitle: Example\n---\nflowchart LR\n'
                  ' a["#quot;Hello#quot;"] --> b["#91;OK#93;"]\n'
                  ' classDef default fill:#123456;')
        svg = render_svg(source, "dark")
        labels = ["".join(node.itertext())
                  for node in ElementTree.fromstring(svg).findall(".//{*}text")]
        self.assertIn("Example", labels)
        self.assertIn('"Hello"', labels)
        self.assertIn("[OK]", labels)
        self.assertIn("#123456", svg)

    def test_concurrent_previews_only_draw_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        import time

        start = Barrier(4)

        def preview_diagram(_):
            start.wait(timeout=5)
            return render_diagram("graph TD\n A --> B", "default")

        def layout(*_):
            time.sleep(0.05)
            return "<svg/>"

        with TemporaryDirectory() as cache, \
                patch("mdview.mermaid.QStandardPaths.writableLocation", return_value=cache), \
                patch("mdview.mermaid.render_svg", side_effect=layout) as render, \
                ThreadPoolExecutor(4) as workers:
            paths = list(workers.map(preview_diagram, range(4)))
            self.assertEqual(len(set(paths)), 1)
            render.assert_called_once()

    def test_syntax_error_is_a_readable_value_error(self):
        from mdview.mermaid import render_svg
        with self.assertRaises(ValueError) as caught:
            render_svg("flowchart TD\n  a -->", "default")
        self.assertTrue(str(caught.exception))
        self.assertNotIn("\n", str(caught.exception))

    def test_attribute_fence_is_a_diagram(self):
        self.assertIn("data-mdview-mermaid", preview("```{ .mermaid }\ngraph TD\n```"))

    def test_unexpected_render_error_falls_back_to_source(self):
        # An exception escaping the Qt slot would abort the app
        failed = Future()
        browser = MarkdownBrowser()
        with patch("mdview.mermaid.worker.submit", return_value=failed):
            browser.setHtml(preview("```mermaid\ngraph TD\n```"))
        failed.set_exception(RuntimeError("browser crashed"))
        self.app.processEvents()
        self.assertEqual(browser.toPlainText(), "browser crashed\ngraph TD")

    def test_wide_diagram_fits_the_window(self):
        from mdview.styles import markdown_css
        from mdview.theme import theme_colors

        css = markdown_css(theme_colors(False), False)
        browser = MarkdownBrowser()
        browser.resize(800, 600)
        browser.show()
        with patch("mdview.mermaid.worker.submit", return_value=loaded(800, 200)):
            browser.setHtml(convert_markdown("```mermaid\ngraph LR\n```", css, "", ""))
        self.app.processEvents()
        self.assertEqual(browser.horizontalScrollBar().maximum(), 0)
        shrunk = browser._diagram_images[0].charFormat().toImageFormat()
        self.assertLess(shrunk.width(), 800)
        # The reading column stops growing at its maximum width, which
        # is wider than this diagram
        browser.resize(3000, 600)
        self.app.processEvents()
        fitted = browser._diagram_images[0].charFormat().toImageFormat()
        # Never larger than the text's own scale
        self.assertEqual(fitted.width(), 800 * DOCUMENT_POINT_SIZE / 10)
        browser.close()

    def test_diagram_follows_zoom(self):
        from PyQt6.QtCore import QSettings

        with TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder) / "s.ini"), QSettings.Format.IniFormat)
            browser = MarkdownBrowser(str(Path(folder) / "doc.md"), settings=settings)
            browser.resize(1200, 800)
            browser.show()
            with patch("mdview.mermaid.worker.submit", return_value=loaded(300, 150)):
                browser.setHtml(preview("```mermaid\ngraph LR\n```"))
            self.app.processEvents()

            def width():
                return browser._diagram_images[0].charFormat().toImageFormat().width()

            # Diagrams grow with the text, natural size being for 10-point text
            initial = 300 * DOCUMENT_POINT_SIZE / 10
            self.assertEqual(width(), initial)
            browser.zoomIn(4)
            self.assertGreater(width(), initial)
            browser.zoomOut(4)
            self.assertEqual(width(), initial)
            browser.close()

    def test_resized_diagram_is_drawn_again_once_resizing_pauses(self):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QImage, QTextDocument
        from mdview import mermaid

        browser = MarkdownBrowser()
        browser.resize(1600, 600)
        browser.show()
        with patch("mdview.mermaid.worker.submit", return_value=loaded(800, 200)):
            browser.setHtml(preview("```mermaid\ngraph LR\n```"))
        self.app.processEvents()

        def picture_width():
            picture = browser.document().resource(
                QTextDocument.ResourceType.ImageResource.value, QUrl("mdview-diagram:0"))
            return QImage(picture).width()

        self.assertEqual(picture_width(), 800)  # Drawn at its size from the start
        with patch("mdview.mermaid.worker.submit", wraps=mermaid.worker.submit) as submit:
            for width in range(700, 500, -20):
                browser.resize(width, 600)
                self.app.processEvents()
            shown = browser._diagram_images[0].charFormat().toImageFormat().width()
            self.assertLess(shown, 600)  # The layout follows at once
            self.assertEqual(submit.call_count, 0)  # The drawing waits
            target = browser._diagram_pixels(shown)
            self.assertTrue(pump(self.app, lambda: abs(picture_width() - target) <= 1))
            self.assertEqual(submit.call_count, 1)
        browser.close()

    def test_loading_card_until_diagram_arrives(self):
        pending = Future()
        browser = MarkdownBrowser()
        browser.resize(800, 600)
        browser.show()
        with patch("mdview.mermaid.worker.submit", return_value=pending):
            browser.setHtml(preview("before\n\n```mermaid\ngraph TD\n```\n\nafter"))
        self.app.processEvents()
        [card] = browser._pending_rects()
        self.assertGreater(card.width(), 400)
        self.assertTrue(browser._spinner.isActive())
        pending.set_exception(ValueError("syntax error"))
        self.app.processEvents()
        self.assertEqual(browser._pending_rects(), [])
        self.assertFalse(browser._spinner.isActive())
        browser.close()

    def test_copy_diagram_image_and_source(self):
        from PyQt6.QtGui import QColor
        from mdview.mermaid import SCALE

        browser = MarkdownBrowser()
        browser.resize(800, 600)
        browser.apply_table_colors("#1f1f1f", "#3c3c3c")
        browser.show()
        with patch("mdview.mermaid.worker.submit", return_value=loaded(150, 75, "none")):
            browser.setHtml(preview("text\n\n```mermaid\ngraph TD\n```"))
        self.app.processEvents()
        rect = browser._image_rect(browser._diagram_images[0])
        self.assertIsNone(browser.diagram_at(rect.topLeft() - QPoint(5, 5)))
        diagram = browser.diagram_at(rect.center())
        self.assertEqual(diagram.stringProperty(DIAGRAM_SOURCE), "graph TD\n")
        self.assertTrue(browser.copy_diagram_image(diagram))
        copied = QApplication.clipboard().image()
        self.assertEqual((copied.width(), copied.height()), (150 * SCALE, 75 * SCALE))
        # The transparent background is filled with the page colour
        self.assertEqual(copied.pixelColor(0, 0), QColor("#1f1f1f"))
        browser.close()

    def test_cache_drops_least_recently_used(self):
        import time
        from mdview.mermaid import trim_cache

        with TemporaryDirectory() as folder:
            cache = Path(folder)
            now = time.time()
            for age, name in enumerate(("newest", "middle", "oldest")):
                file = cache / f"{name}.png"
                file.write_bytes(b"x" * 100)
                os.utime(file, (now - age * 60, now - age * 60))
            trim_cache(cache, limit=250)
            self.assertEqual(sorted(p.stem for p in cache.glob("*.png")), ["middle", "newest"])

    def test_redisplay_reuses_diagram_resources(self):
        # Qt keeps a document's resources across setHtml: a fresh name per
        # render stranded a full copy of every diagram each time
        from PyQt6.QtGui import QImage, QTextDocument
        from PyQt6.QtCore import QUrl

        browser = MarkdownBrowser()
        browser.resize(800, 600)
        browser.show()
        for _ in range(3):
            with patch("mdview.mermaid.worker.submit", return_value=loaded(400, 200)):
                browser.setHtml(preview("```mermaid\ngraph TD\n```"))
            self.app.processEvents()
        names = {placed.charFormat().toImageFormat().name()
                 for placed in browser._diagram_images}
        self.assertEqual(names, {"mdview-diagram:0"})
        with patch("mdview.mermaid.worker.submit", return_value=Future()):
            browser.setHtml(preview("no diagrams"))
        left = browser.document().resource(
            QTextDocument.ResourceType.ImageResource.value, QUrl("mdview-diagram:0"))
        self.assertTrue(left is None or QImage(left).isNull())
        browser.close()

    def test_drawing_works_without_worker_processes(self):
        from mdview import mermaid
        svg = mermaid.render_svg("flowchart LR\n  a --> b", "default")
        with patch("mdview.mermaid._acquire_pool", side_effect=OSError("no processes")):
            png = mermaid.draw_png(svg)
        self.assertTrue(png.startswith(b"\x89PNG"))

    def test_idle_drawing_processes_are_released(self):
        import time
        from mdview import mermaid
        svg = mermaid.render_svg("flowchart LR\n  a --> b", "default")
        with patch("mdview.mermaid.DRAWERS_IDLE_SECONDS", 0.2):
            self.assertTrue(mermaid.draw_png(svg).startswith(b"\x89PNG"))
            self.assertIsNotNone(mermaid._pool)
            deadline = time.time() + 5
            while mermaid._pool is not None and time.time() < deadline:
                time.sleep(0.05)
        self.assertIsNone(mermaid._pool)

    def test_failing_drawing_processes_fall_back_for_good(self):
        # Workers can fail to start, e.g. when the main script isn't a file
        from concurrent.futures import Future as PoolFuture
        from mdview import mermaid

        class DeadPool:
            def submit(self, *args):
                failed = PoolFuture()
                failed.set_exception(ConnectionResetError(104, "Connection reset by peer"))
                return failed

            def shutdown(self, **kwargs):
                pass

        svg = mermaid.render_svg("flowchart LR\n  a --> b", "default")
        with patch("mdview.mermaid._processes_failed", False), \
                patch("mdview.mermaid._acquire_pool", return_value=DeadPool()), \
                patch("mdview.mermaid._release_pool"):
            self.assertTrue(mermaid.draw_png(svg).startswith(b"\x89PNG"))
            self.assertTrue(mermaid._processes_failed)

    def test_warm_up_skips_layout_for_cached_diagrams(self):
        from mdview import mermaid
        page = "# Doc\n\n```mermaid\nflowchart LR\n  a --> b\n```\n"
        with TemporaryDirectory() as cache, \
                patch("mdview.mermaid.QStandardPaths.writableLocation", return_value=cache), \
                patch("mdview.mermaid._engine_instance", None), \
                patch("mdview.mermaid._pool", None), \
                patch("mdview.mermaid._processes_failed", False), \
                patch("mdview.mermaid.worker.submit") as submit:
            mermaid.warm_up("# No diagrams", "dark")
            submit.assert_not_called()
            mermaid.warm_up(page, "dark")
            submit.assert_called_once_with(mermaid._warm, True)  # Not laid out yet
            path = mermaid.cache_path("flowchart LR\n  a --> b\n", "dark")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("<svg/>")
            submit.reset_mock()
            mermaid.warm_up(page, "dark")
            # Cached: only the drawing processes are needed
            submit.assert_called_once_with(mermaid._warm, False)
            submit.reset_mock()
            with patch("mdview.mermaid._pool", object()):
                mermaid.warm_up(page, "dark")
            submit.assert_not_called()  # Cached and the processes are running
