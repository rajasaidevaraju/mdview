"""Local Mermaid rendering: merman lays diagrams out, resvg draws them.

Neither needs a browser or Node, so a diagram takes a fraction of a second
rather than the seconds a headless Chrome launch costs. Laid-out SVGs are
cached on disk by source and theme; the browser draws them at the size they
are shown, so no oversized picture is kept and scaled down.
"""

import hashlib
import html
import json
import os
import re
import tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from threading import Lock, Thread, Timer, current_thread
from typing import NamedTuple
from weakref import WeakValueDictionary

from PyQt6.QtCore import QStandardPaths
from PyQt6.QtGui import QImage

from .fonts import FONT_DIR

# Processes that draw diagrams side by side, leaving a core for the UI. More
# would draw a page of many diagrams sooner, at ~50 MB each in a system monitor
DRAWERS = max(1, min(2, (os.cpu_count() or 2) - 1))
# Their memory is given back once diagrams stop coming
DRAWERS_IDLE_SECONDS = 15
# A separate queue keeps diagrams from delaying Markdown previews. One
# thread per drawer: each mostly waits on its drawing process.
worker = ThreadPoolExecutor(max_workers=DRAWERS, thread_name_prefix="mdview-mermaid")
# The resolution a diagram is copied to the clipboard at
SCALE = 2
# Bump when the drawing pipeline changes, so cached diagrams are redrawn
PIPELINE = "merman-v6"
MISSING = "Mermaid needs merman and resvg-py: pip install -r requirements.txt"
# Every edit of every diagram, in each theme, adds a file; past this the
# least recently used ones go
CACHE_LIMIT = 100 * 1024 * 1024

# One engine for every thread: layout is short, and merman refuses a call
# while another is running on the same engine
_engine_lock = Lock()
_engine_instance = None

# Simultaneous previews of the same cache entry share one cold render.
_cache_locks = WeakValueDictionary()
_cache_locks_guard = Lock()

_pool_lock = Lock()
_pool = None
_pool_users = 0
_idle_timer = None
# Set once worker processes have failed; drawing then stays in-process
_processes_failed = False

# merman wraps decimal character references as literal text. Its named forms
# for angle brackets and ampersands survive both wrapping and SVG escaping.
LABEL_ENTITIES = re.compile(r"&?#(38|60|62);")
NAMED_ENTITIES = {"38": "#amp;", "60": "#lt;", "62": "#gt;"}
ESCAPED_ENTITY = re.compile(r"&amp;(#\d+|[a-zA-Z][a-zA-Z0-9]*);")
VIEW_BOX = re.compile(r'viewBox="([^"]+)"')
CACHED = (".svg", ".png")  # .png: pictures left by earlier versions


class Diagram(NamedTuple):
    """A laid-out diagram and its first picture."""
    path: Path
    svg: str
    width: float  # natural size, in CSS pixels
    height: float
    image: QImage  # drawn at the zoom the caller asked for


def natural_size(svg):
    """The size a diagram is drawn at with zoom 1: its viewBox's."""
    match = VIEW_BOX.search(svg)
    if match is None:
        raise ValueError("Mermaid produced a diagram without a size.")
    _, _, width, height = map(float, match[1].replace(",", " ").split())
    return width, height


def diagram_style(theme):
    """Mermaid settings drawing a diagram in MdView's palette, and its page colour."""
    from .theme import theme_colors
    dark = theme == "dark"
    colors = theme_colors(dark)
    text, muted, page = colors['html_text'], colors['text_muted'], colors['html_bg']
    node = "#252a31" if dark else "#eef4fb"
    border = "#3d6a96" if dark else "#7aa7d6"
    variables = {
        "darkMode": dark,
        "background": page,
        "fontFamily": "Inter",
        "fontSize": "15px",
        "primaryColor": node, "primaryBorderColor": border, "primaryTextColor": text,
        "secondaryColor": colors['blockquote_bg'], "secondaryBorderColor": colors['table_border'],
        "secondaryTextColor": text,
        "tertiaryColor": colors['pre_bg'], "tertiaryBorderColor": colors['table_border'],
        "tertiaryTextColor": text,
        "lineColor": muted, "textColor": text, "titleColor": text,
        "edgeLabelBackground": page,
        "clusterBkg": colors['pre_bg'], "clusterBorder": colors['table_border'],
        "nodeTextColor": text,
        "noteBkgColor": colors['blockquote_bg'], "noteBorderColor": colors['blockquote_border'],
        "noteTextColor": text,
        "actorBkg": node, "actorBorder": border, "actorTextColor": text,
        "actorLineColor": muted, "signalColor": muted, "signalTextColor": text,
        "labelBoxBkgColor": node, "labelBoxBorderColor": border, "labelTextColor": text,
        "activationBkgColor": colors['blockquote_bg'], "activationBorderColor": border,
        "sequenceNumberColor": page,
        "pieStrokeColor": page, "pieOuterStrokeColor": border,
        "pieSectionTextColor": "#ffffff" if dark else "#1f1f1f",
        "pieTitleTextColor": text, "pieLegendTextColor": text,
    }
    # Pie slices otherwise derive from the box colour, near-black in the
    # dark theme, and come out indistinguishable
    slices = (["#3d6a96", "#4e8a6b", "#a0773c", "#7d5a9e", "#a05252", "#3c8c8c"] if dark
              else ["#7aa7d6", "#86c4a2", "#e0b878", "#b79ad6", "#e09a9a", "#80c8c8"])
    for index, color in enumerate(slices * 2, start=1):
        variables[f"pie{index}"] = color
    config = {
        "theme": "base",
        # The "neo" look strokes boxes with a fading gradient and a drop
        # shadow; classic gives every side the same solid border
        "look": "classic",
        "themeVariables": variables,
        # Labels as SVG text: HTML labels need a browser to draw them
        "htmlLabels": False,
        "flowchart": {"htmlLabels": False, "curve": "basis", "padding": 12},
    }
    return config, page


@lru_cache(maxsize=2)
def _render_options(theme):
    config, page = diagram_style(theme)
    return json.dumps({"site_config": config}, sort_keys=True), page


def polish(svg, page):
    """Fix up merman's SVG for drawing outside a browser."""
    # Round box corners; rounding through Mermaid's stylesheet needs a browser
    svg = re.sub(r'<rect(?![^>]*\brx=)([^>]*class="basic label-container")',
                 r'<rect rx="6" ry="6"\1', svg)
    # Opaque edge-label backgrounds, so the edge line doesn't run through
    # the text; inline, to win over Mermaid's half-transparent CSS
    svg = svg.replace('class="background" style=""',
                      f'class="background" style="fill:{page};opacity:1"')

    # Labels wider than their edge's lane spill past merman's viewBox
    def pad(match):
        x, y, width, height = map(float, match[1].split())
        return f'viewBox="{x - 24} {y - 8} {width + 48} {height + 16}"'

    svg = re.sub(r'viewBox="([^"]+)"', pad, svg, count=1)
    # Decode remaining Mermaid character references only after layout, where
    # quotes and brackets in label text cannot change the diagram grammar.
    if "&amp;" in svg:
        def decode_label(match):
            return ESCAPED_ENTITY.sub(
                lambda ref: html.escape(html.unescape("&" + ref[1] + ";"), quote=False),
                match[0])
        svg = re.sub(r"(?<=>)[^<>]+(?=<)", decode_label, svg)
    return svg


def _measurer():
    from merman.merman_uniffi import (MermanTextMeasurer, MermanTextMeasureResult,
                                      MermanTextMeasurementResultKind as Kind)
    from PyQt6.QtGui import QFont, QFontMetricsF

    class InterMeasurer(MermanTextMeasurer):
        """Text widths from Inter's real metrics, the font diagrams are drawn in.

        merman's built-in metrics are for Mermaid's default font; Inter is
        wider, and text would overflow its boxes. Only widths are answered:
        merman's own vertical metrics already suit Inter.
        """

        WIDTHS = {"COMPUTED_LENGTH", "TSPAN_B_BOX_WIDTH", "CANVAS_MEASURE_TEXT_WIDTH",
                  "SIMPLE_B_BOX_WIDTH", "RAW_B_BOX_WIDTH", "WRAP_PROBE_B_BOX_WIDTH",
                  "BOUNDING_CLIENT_RECT_WIDTH"}

        def __init__(self):
            super().__init__()
            self._metrics = {}

        def _font_metrics(self, request):
            key = (request.font_size, request.font_weight, request.font_style)
            metrics = self._metrics.get(key)
            if metrics is None:
                font = QFont("Inter")
                font.setPixelSize(max(1, round(request.font_size)))
                weight = str(request.font_weight or "").lower()
                font.setBold(weight in ("bold", "bolder")
                             or (weight.isdigit() and int(weight) >= 600))
                font.setItalic(request.font_style == "italic")
                metrics = self._metrics[key] = QFontMetricsF(font)
            return metrics

        def measure(self, request):
            try:
                if request.operation.name not in self.WIDTHS:
                    return None
                metrics = self._font_metrics(request)
                text = request.text
                width = max(metrics.horizontalAdvance(line) for line in text.split("\n"))
                width += request.letter_spacing * len(text)
                kind = Kind.LENGTH if request.operation.name == "COMPUTED_LENGTH" else Kind.METRICS
                return MermanTextMeasureResult(
                    result_kind=kind, width=width, height=metrics.height(), length=width,
                    line_count=text.count("\n") + 1, bbox_left=None, bbox_right=None,
                    raw_width=width)
            except Exception:
                return None  # merman falls back to its own metrics

    return InterMeasurer()


def _engine():
    """The merman engine, measuring text in Inter. Call with _engine_lock held."""
    global _engine_instance
    if _engine_instance is None:
        try:
            from merman.merman_uniffi import MermanEngine, MermanEngineServices
        except ImportError:
            raise ValueError(MISSING) from None
        from .fonts import load_fonts
        load_fonts()
        services = MermanEngineServices().with_text_measurer(_measurer())
        _engine_instance = MermanEngine(None, services)
    return _engine_instance


def _message(error):
    """The first useful line of a renderer error."""
    for line in str(error).splitlines():
        if line.strip():
            return line.strip()[:240]
    return "Mermaid could not render this diagram."


def _diagnosis(error, text):
    """A readable message for a merman error, with the line it points at.

    merman's own message is a dump of its error record; the diagnostic in
    it carries a kind and a character offset into the laid-out text.
    """
    try:
        diagnostic = json.loads(error.details_json)["diagnostic"]
        kind = diagnostic["code"]
        start = diagnostic["span"]["start"]
    except (AttributeError, KeyError, TypeError, ValueError):
        return _message(error)
    # Rust reports byte offsets into the UTF-8 input.
    line = 1 + text.encode().count(b"\n", 0, start)
    where = f" on line {line}"
    if "parse" in kind:
        return f"Mermaid syntax error{where}."
    return f"Mermaid could not render this diagram ({kind}){where}."


def render_svg(source, theme):
    options, page = _render_options(theme)
    text = LABEL_ENTITIES.sub(lambda ref: NAMED_ENTITIES[ref[1]], source)
    with _engine_lock:
        engine = _engine()
        try:
            svg = engine.render_svg(text, options)
        except Exception as error:
            raise ValueError(_diagnosis(error, text)) from None
    return polish(svg, page)


def _end_with_app(app_pid):
    """Pool initializer: end this drawing process when the app ends.

    A clean quit shuts the pool down, but a crash leaves nobody to: the
    processes would linger, holding their memory, until logout.
    """
    def watch():
        if os.name == "nt":
            # os.kill can't be used to look there: it would act on the app
            import multiprocessing
            multiprocessing.parent_process().join()
            os._exit(0)
        try:
            import select
            # Readable once the app has exited
            select.select([os.pidfd_open(app_pid)], [], [])
        except (AttributeError, OSError):
            # No pidfd here (or the app is gone already): look now and then
            import time
            while True:
                try:
                    os.kill(app_pid, 0)
                except ProcessLookupError:
                    break
                except OSError:
                    pass
                time.sleep(2)
        os._exit(0)

    Thread(target=watch, daemon=True, name="mdview-app-watch").start()


def _acquire_pool():
    """The drawing processes, started if need be; pair with _release_pool."""
    global _pool, _pool_users, _idle_timer
    with _pool_lock:
        if _processes_failed:
            raise OSError("Drawing processes are unavailable")
        if _idle_timer is not None:
            _idle_timer.cancel()
            _idle_timer = None
        if _pool is None:
            import multiprocessing
            # Not fork: forking a process that runs Qt's threads is unsafe
            method = "forkserver" if "forkserver" in multiprocessing.get_all_start_methods() else "spawn"
            _pool = ProcessPoolExecutor(DRAWERS, mp_context=multiprocessing.get_context(method),
                                        initializer=_end_with_app, initargs=(os.getpid(),))
        _pool_users += 1
        return _pool


def _release_pool():
    global _pool_users, _idle_timer
    with _pool_lock:
        _pool_users -= 1
        if _pool_users == 0 and _pool is not None:
            _idle_timer = Timer(DRAWERS_IDLE_SECONDS, _close_idle_pool)
            _idle_timer.daemon = True
            _idle_timer.start()


def _close_idle_pool():
    global _pool, _idle_timer
    with _pool_lock:
        if _idle_timer is not current_thread():
            return  # A new request replaced this timer while it waited for the lock.
        _idle_timer = None
        if _pool_users == 0 and _pool is not None:
            _pool.shutdown(wait=False, cancel_futures=True)
            _pool = None


def _give_up_on_processes(broken):
    """Stop using worker processes for this session.

    They can fail to start at all, for example when the app's main script
    isn't a file the workers can import; retrying would fail every diagram.
    """
    global _pool, _processes_failed
    with _pool_lock:
        _processes_failed = True
        if _pool is broken:
            _pool = None
    try:
        broken.shutdown(wait=False, cancel_futures=True)
    except Exception:
        pass


def draw_png(svg, zoom=SCALE):
    """PNG bytes for svg, drawn in a worker process when one can be had."""
    from . import _draw
    try:
        import resvg_py  # noqa: F401
    except ImportError:
        raise ValueError(MISSING) from None
    try:
        pool = _acquire_pool()
    except (OSError, ValueError, RuntimeError):
        pool = None  # No processes allowed here: draw in this one
    pool_failed = False
    try:
        if pool is not None:
            try:
                return pool.submit(_draw.draw, svg, zoom, FONT_DIR).result()
            except ValueError:
                raise  # resvg rejected the SVG; repeating the draw cannot help
            except Exception:
                pool_failed = True  # The drawing or the pool; drawing here tells which
        try:
            png = _draw.draw(svg, zoom, FONT_DIR)
        except Exception as error:
            raise ValueError(_message(error)) from None
        if pool_failed:
            _give_up_on_processes(pool)  # It drew here, so the pool was at fault
        return png
    finally:
        if pool is not None:
            _release_pool()


def cache_path(source, theme):
    cache = Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.CacheLocation)) / "mermaid"
    options, _ = _render_options(theme)
    digest = hashlib.sha256(f"{PIPELINE}:{options}\0{source}".encode()).hexdigest()
    return cache / f"{digest}.svg"


def _warm(layout=True):
    if layout:
        with _engine_lock:
            _engine()
    pool = _acquire_pool()
    try:
        from ._draw import ready
        pool.submit(ready).result()
    finally:
        _release_pool()


def warm_up(markdown, theme):
    """Overlap engine and process startup with previewing a page's diagrams.

    Every diagram is drawn, so the drawing processes are wanted for any; the
    layout engine only for one that isn't cached.
    """
    need_pool = _pool is None and not _processes_failed
    need_engine = _engine_instance is None
    if not need_pool and not need_engine:
        return
    from markdown.extensions.fenced_code import FencedBlockPreprocessor
    from .render import is_mermaid_fence
    fences = [fence for fence in FencedBlockPreprocessor.FENCED_BLOCK_RE.finditer(markdown)
              if is_mermaid_fence(fence)]
    if not fences:
        return
    layout = need_engine and any(not cache_path(fence["code"], theme).is_file()
                                 for fence in fences)
    if layout or need_pool:
        worker.submit(_warm, layout)


def draw_image(svg, zoom):
    """svg drawn at zoom times its natural size."""
    image = QImage.fromData(draw_png(svg, zoom))
    if image.isNull():
        raise ValueError("Mermaid produced an unreadable image.")
    return image


def load_diagram(source, theme, fit):
    """The diagram for source, drawn at the zoom fit picks from its natural size.

    fit(width, height) runs in this worker thread, so it must only read
    values captured when the request was made.
    """
    path = render_diagram(source, theme)
    try:
        svg = path.read_text(encoding="utf-8")
    except OSError:
        # Trimmed from the cache by another instance between write and read
        path.unlink(missing_ok=True)
        path = render_diagram(source, theme)
        svg = path.read_text(encoding="utf-8")
    width, height = natural_size(svg)
    return Diagram(path, svg, width, height, draw_image(svg, fit(width, height)))


def render_diagram(source, theme):
    """The cached SVG file for source, laid out if need be."""
    path = cache_path(source, theme)
    with _cache_locks_guard:
        lock = _cache_locks.get(path)
        if lock is None:
            lock = _cache_locks[path] = Lock()
    with lock:
        return _render_cached(path, source, theme)


def _render_cached(path, source, theme):
    cache = path.parent
    if path.is_file():
        try:
            os.utime(path)  # Recently used: keep it when the cache is trimmed
        except OSError:
            pass
        return path
    svg = render_svg(source, theme)
    cache.mkdir(parents=True, exist_ok=True)
    # Publish only finished files, including across concurrent app instances.
    descriptor, temporary = tempfile.mkstemp(dir=cache, suffix=".svg.tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(svg)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    trim_cache(cache)
    return path


def trim_cache(cache, limit=CACHE_LIMIT):
    """Delete the least recently used diagrams until the cache fits in limit."""
    try:
        files = []
        for entry in os.scandir(cache):
            if entry.name.endswith(CACHED) and entry.is_file():
                stat = entry.stat()
                files.append((stat.st_mtime, stat.st_size, entry.path))
    except OSError:
        return
    total = sum(size for _, size, _ in files)
    if total <= limit:
        return
    for _, size, file in sorted(files):
        if total <= limit:
            break
        try:
            os.unlink(file)
            total -= size
        except OSError:
            pass  # Another instance got there first, or it's in use
