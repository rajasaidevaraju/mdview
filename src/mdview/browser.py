"""The rendered-markdown view, with click-to-copy for inline code."""

import html as html_text
import os
import re
from uuid import uuid4
from urllib.parse import quote

from PyQt6.QtCore import (QEvent, QMimeData, QObject, pyqtSignal, QPoint, QPointF, QRect, QRectF, QSizeF, Qt,
                          QTimer, QUrl)
from PyQt6.QtGui import (QBrush, QColor, QDesktopServices, QFontMetricsF, QIcon, QImage, QKeySequence, QPainter,
                         QPainterPath, QPen, QTextBlockFormat, QTextCursor, QTextDocument,
                         QTextDocumentFragment, QTextFormat, QTextImageFormat, QTextListFormat,
                         QTextTable)
from PyQt6.QtWidgets import QApplication, QTextBrowser, QToolTip

from .code_blocks import (CODE_PADDING, CODE_RADIUS, block_text, find_code_blocks,
                          line_text, pad_code_blocks, parse_assignment)
from .context_menu import ContextMenu
from .fonts import DOCUMENT_POINT_SIZE, MONO_FALLBACK, mono_family
from .icons import svg_icon
from .paths import MEDIA_DIR
from .render import convert_markdown, preview_worker
from .toast import show_toast
from .zoom import WheelZoom, clamp_points

# A link whose target uses this scheme copies the rest of the target instead
# of navigating, so a document can show one string and copy another:
#     [`configuration`](<copy:npm run migrate configuration>)
COPY_SCHEME = "copy:"

DIAGRAM_BLOCK = re.compile(r'<pre data-mdview-mermaid="(dark|default)">(.*?)</pre>', re.DOTALL)
# A diagram's natural size, kept on its image so it can shrink to fit a
# narrow window and grow back when the window widens
DIAGRAM_WIDTH = QTextFormat.Property.UserProperty + 1
DIAGRAM_HEIGHT = QTextFormat.Property.UserProperty + 2
# Marks the blank stand-in image a diagram occupies while it renders; the
# card and spinner are painted over it
DIAGRAM_PENDING = QTextFormat.Property.UserProperty + 3
DIAGRAM_SOURCE = QTextFormat.Property.UserProperty + 4
# The width in device pixels the diagram's picture was drawn at
DIAGRAM_PIXELS = QTextFormat.Property.UserProperty + 5
DIAGRAM_FILE = QTextFormat.Property.UserProperty + 6
PENDING_IMAGE = "mdview-diagram:pending"
PENDING_HEIGHT = 120
# Diagrams are drawn again at their new size once resizing or zooming has
# paused this long; until then Qt stretches the picture they have
REDRAW_DELAY_MS = 120
SPINNER_RADIUS = 9

# The hover chip is painted, not applied as a character format: Qt's text
# formats can only fill a plain rectangle, and recolouring the text itself
# fights whatever colour the code already has
HOVER_FILL_ALPHA = 48
HOVER_RADIUS = 5

# Inline code sits on a rounded chip, painted for the same reason; this is
# how far it reaches past the text, sideways and up and down
CHIP_PADDING = (2, 1)
CHIP_RADIUS = 5
# The bar beside a quote: its width, and its distance left of the text
QUOTE_BAR, QUOTE_GAP = 3, 16

# A table's columns are rounded to whole pixels, which can leave it this much
# wider than the page: not worth a scroll bar
STRAY_WIDTH = 6

# Qt's rich text ignores border-radius, so table corners are painted over
TABLE_RADIUS = 8
TABLE_BORDER = 2
HOVER_ROW_ALPHA = 12

# Qt's rich text ignores the body's padding, max-width and auto margins, so
# the reading column is made from viewport margins: at least GUTTER on each
# side, and no wider than COLUMN_WIDTH (scaled with the text) in a wide window
COLUMN_WIDTH = 900
# The text size COLUMN_WIDTH and diagrams' natural sizes are meant for
SCALE_POINTS = 10
GUTTER = 40
# The space above the first line and below the last
DOCUMENT_MARGIN = 24

# Qt's rich text ignores borders on blocks, so the rules under h1 and h2 are
# painted: (thickness, gap below the text as a fraction of the line height)
HEADING_RULES = {1: (1, 0.2), 2: (1, 0.2)}

BULLET_STYLES = (QTextListFormat.Style.ListDisc, QTextListFormat.Style.ListCircle,
                 QTextListFormat.Style.ListSquare)

# Qt places a bullet one space from the text, at a third of the line
# height, which reads as cramped: bullets are painted instead.
# (gap between bullet and text, diameter) as fractions of the font's height
BULLET_GAP = 0.6
BULLET_SIZE = 0.3
# Where a list whose bullets are painted here keeps its own style. Qt is told
# the list has none: a transparent bullet still shows when it is selected, as
# Qt then draws it in the selection's text colour.
PAINTED_BULLET = QTextFormat.Property.UserProperty.value + 40
NO_LIST_STYLE = 0


# The copy button in a hovered code block's top-right corner
COPY_BUTTON = 26
COPY_BUTTON_INSET = 7
COPY_ICON = 15
# How long the button shows a tick after copying
COPIED_MS = 1200


class CopySpan:
    """A run of text a click copies, shaped like a QTextFragment for the
    hover code. Its highlight says what a click takes: no hint is shown."""

    def __init__(self, position, length, text):
        self._position, self._length, self._text = position, length, text

    def position(self):
        return self._position

    def length(self):
        return self._length

    def text(self):
        return self._text


def zoom_key(path):
    return "document_zoom/" + quote(os.path.abspath(path), safe="")


def stored_zoom(settings, path):
    """The saved zoom offset, in points, for the document at path."""
    if settings is None or not path:
        return 0.0
    try:
        return settings.value(zoom_key(path), 0, type=float)
    except (TypeError, ValueError):
        return 0.0


# The default size that saved zooms are counted from; absent before documents
# had a default of their own and started at the interface's 10 points
ZOOM_BASE_KEY = "document_zoom_base"
OLD_ZOOM_BASE = 10


def migrate_zooms(settings):
    """Recount saved zooms from today's default size, so that documents
    zoomed under an older one keep the size they were left at."""
    base = settings.value(ZOOM_BASE_KEY, OLD_ZOOM_BASE, type=float)
    if base == DOCUMENT_POINT_SIZE:
        return
    settings.beginGroup("document_zoom")
    for key in settings.childKeys():
        try:
            offset = settings.value(key, 0, type=float)
        except (TypeError, ValueError):
            offset = 0
        moved = base + offset - DOCUMENT_POINT_SIZE
        if offset and moved:
            settings.setValue(key, moved)
        else:
            settings.remove(key)
    settings.endGroup()
    settings.setValue(ZOOM_BASE_KEY, DOCUMENT_POINT_SIZE)


def carry_zoom(settings, old_path, new_path):
    """Keep a document's zoom when its file moves."""
    old_key, new_key = zoom_key(old_path), zoom_key(new_path)
    if settings.contains(old_key):
        settings.setValue(new_key, settings.value(old_key))
        settings.remove(old_key)
    else:
        settings.remove(new_key)


class _RenderCompletion(QObject):
    # The future keeps this emitter alive even if its browser is closed.
    finished = pyqtSignal(object)

    def notify(self, future):
        try:
            self.finished.emit(future)
        except RuntimeError:
            pass  # The browser closed first: no one is left to tell.


class MarkdownBrowser(QTextBrowser):
    preview_ready = pyqtSignal()

    def __init__(self, file_path=None, *, settings=None):
        super().__init__()
        self.file_path = file_path
        self._settings = settings
        font = self.font()
        font.setPointSizeF(DOCUMENT_POINT_SIZE)
        self.setFont(font)
        # Whether the font shows the document's zoom yet
        self._zoom_applied = False
        self._zoom_path = None
        self._wheel_zoom = WheelZoom(self, self._zoom_steps)
        self.rendered = False
        self.mtime = None
        self._pending = None
        self._queued_render = None
        self._diagrams = {}
        # Each shown diagram's SVG, by cache file: pictures are drawn from it
        # at the size they're shown, so no full-size copy is kept
        self._diagram_svgs = {}
        self._diagram_images = []
        # Redraws in flight: future -> (image cursor, pixels, ratio, page)
        self._redraws = {}
        # Resource name -> the pixel width a redraw is already coming for
        self._redrawing = {}
        # Counts documents shown, so late redraws for an old one are dropped
        self._page = 0
        self._redraw_timer = QTimer(self)
        self._redraw_timer.setSingleShot(True)
        self._redraw_timer.setInterval(REDRAW_DELAY_MS)
        self._redraw_timer.timeout.connect(self._redraw_diagrams)
        self._redraw_completion = _RenderCompletion()
        self._redraw_completion.finished.connect(
            self._redraw_ready, Qt.ConnectionType.QueuedConnection)
        # Image resources given to the document. Qt keeps a document's
        # resources across setHtml, so these are reused by position and
        # emptied when unused: fresh names would strand every render's images.
        self._diagram_resources = 0
        self._spinner_angle = 0
        self._spinner = QTimer(self)
        self._spinner.setInterval(33)
        self._spinner.timeout.connect(self._spin)
        self._diagram_completion = _RenderCompletion()
        self._diagram_completion.finished.connect(
            self._diagram_ready, Qt.ConnectionType.QueuedConnection)
        self._load_timer = QTimer(self)
        self._completion = _RenderCompletion()
        self._completion.finished.connect(self._on_render_done, Qt.ConnectionType.QueuedConnection)
        self._load_timer.setSingleShot(True)
        self._load_timer.setInterval(0)
        self._load_timer.timeout.connect(self._check_loading)
        # Called with (path, fragment) for a link to another document; True
        # if the app showed it, else it opens outside
        self.open_document = None
        self._press_pos = None
        self._hover_frag = None
        self.code_hover_color = "#007acc"
        self.marker_color = None
        self.bullet_color = None
        self.table_colors = None
        self.table_line_colors = None
        self._tables_drawn = None
        self._hover_row = None
        self.heading_colors = None
        self._heading_rules = None
        self._bullets = None
        # Fenced code blocks, their boxes (document coordinates, made on
        # demand), the one under the pointer and the one whose button was
        # pressed or just copied
        self._code_blocks = []
        self._code_rects = None
        self._hover_code = None
        self._over_button = False
        self._button_press = None
        self._copied_code = None
        self._copied_timer = QTimer(self)
        self._copied_timer.setSingleShot(True)
        self._copied_timer.setInterval(COPIED_MS)
        self._copied_timer.timeout.connect(self._end_copied)
        self.code_colors = None
        self.chip_color = None
        self.horizontalScrollBar().rangeChanged.connect(self._hide_stray_scroll)
        self.document().setDocumentMargin(DOCUMENT_MARGIN)
        # (key, rects) for the last span measured: the hovered chip is
        # measured on every mouse move and every paint
        self._span_cache = None
        self.document().contentsChanged.connect(self._forget_layout)
        self.document().documentLayout().documentSizeChanged.connect(
            self._forget_layout)
        # Copy links are handled here, so nothing may open them as URLs
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.anchorClicked.connect(self._on_anchor_clicked)

    def _on_anchor_clicked(self, url):
        if url.toString().startswith(COPY_SCHEME):
            return  # mouseReleaseEvent does the copying
        if url.isRelative():
            # A bare #fragment is a jump inside this document, not something
            # the desktop can open
            if not url.path():
                self.finish_loading()
                self.scrollToAnchor(url.fragment())
                return
            if self.file_path:
                path = os.path.normpath(os.path.join(
                    os.path.dirname(self.file_path), url.path()))
                if (self.open_document is not None
                        and self.open_document(path, url.fragment())):
                    return
                url = QUrl.fromLocalFile(path)
        QDesktopServices.openUrl(url)

    def loadResource(self, resource_type, url):
        path = url.path()
        if (resource_type == QTextDocument.ResourceType.ImageResource.value
                and url.isRelative() and path and not os.path.isabs(path)):
            found = self.media_path(path)
            # An image outside media/ is not loaded at all
            return (super().loadResource(resource_type, QUrl.fromLocalFile(found))
                    if found else None)
        return super().loadResource(resource_type, url)

    def media_path(self, relative):
        """The file a relative image path names inside media/, or None.

        Looked up in media/ itself, so `![](diagram.png)` works; and relative
        to the document, so `![](../media/diagram.png)` — the form other
        previewers resolve too — works as well, as long as it lands in media/.
        """
        media = os.path.realpath(MEDIA_DIR)
        candidates = [os.path.join(media, relative)]
        if self.file_path:
            candidates.append(os.path.join(os.path.dirname(self.file_path), relative))
        for candidate in candidates:
            real = os.path.realpath(candidate)
            try:
                inside = os.path.commonpath([real, media]) == os.path.commonpath([media])
            except ValueError:
                inside = False  # On another drive, on Windows
            if inside and os.path.isfile(real):
                return real
        return None

    def load_in_background(self, source, options):
        self._cancel_loading()
        self._queued_render = (source, *options)
        if self.isVisible():
            self._load_timer.start()

    def _cancel_loading(self):
        self._queued_render = None
        if self._pending is not None:
            self.destroyed.disconnect(self._pending.cancel)
            self._pending.cancel()
            self._pending = None
        self._load_timer.stop()

    def _check_loading(self):
        if self._queued_render is not None:
            self._pending = preview_worker().submit(convert_markdown, *self._queued_render)
            self._queued_render = None
            self.destroyed.connect(self._pending.cancel)
            self._pending.add_done_callback(self._completion.notify)
        elif self._pending is not None and self._pending.done():
            self.finish_loading()

    @property
    def loading(self):
        return self._queued_render is not None or self._pending is not None

    def _on_render_done(self, future):
        if future is self._pending and self.isVisible():
            self.finish_loading()

    def showEvent(self, event):
        super().showEvent(event)
        if self._queued_render is not None or self._pending is not None:
            self._load_timer.start()

    def hideEvent(self, event):
        self._load_timer.stop()
        super().hideEvent(event)

    def finish_loading(self):
        if self._queued_render is not None:
            html = convert_markdown(*self._queued_render)
        elif self._pending is not None:
            html = self._pending.result()
        else:
            return
        cursor = self.textCursor()
        position, anchor = cursor.position(), cursor.anchor()
        scroll = self.verticalScrollBar().value()
        self.setHtml(html)
        cursor = self.textCursor()
        last = self.document().characterCount() - 1
        cursor.setPosition(min(anchor, last))
        cursor.setPosition(min(position, last), QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cursor)
        self.verticalScrollBar().setValue(scroll)
        self.preview_ready.emit()

    def keyPressEvent(self, event):
        if (event.matches(QKeySequence.StandardKey.SelectAll)
                or event.matches(QKeySequence.StandardKey.MoveToEndOfDocument)):
            self.finish_loading()
        # Qt's built-in zoom keys call the C++ zoomIn, bypassing the limits
        if event.matches(QKeySequence.StandardKey.ZoomIn):
            self._zoom_steps(1)
            return
        if event.matches(QKeySequence.StandardKey.ZoomOut):
            self._zoom_steps(-1)
            return
        super().keyPressEvent(event)

    def _restore_zoom(self):
        if self._settings is None:
            return
        self._zoom_applied = True
        if not self.file_path and self._zoom_path is None:
            return
        self._zoom_path = self.file_path
        self._apply_zoom(stored_zoom(self._settings, self.file_path))

    def _apply_zoom(self, offset):
        current = self.font()
        points = clamp_points(DOCUMENT_POINT_SIZE + offset)
        if points != current.pointSizeF():
            current.setPointSizeF(points)
            self.setFont(current)
            # The column grows with the text
            self._update_column()
            # Diagrams are pictures, which a font size doesn't reach
            self._fit_diagrams()

    def zoom_offset(self):
        """Points above (or below) the default size, shared with the editor."""
        if not self._zoom_applied:
            return stored_zoom(self._settings, self.file_path)
        return self.font().pointSizeF() - DOCUMENT_POINT_SIZE

    def set_zoom_offset(self, offset):
        self._zoom_applied = True
        self._apply_zoom(offset)
        self.remember_zoom()

    def remember_zoom(self):
        if self.file_path and self._settings is not None and self._zoom_applied:
            offset = self.zoom_offset()
            key = zoom_key(self.file_path)
            if offset:
                self._settings.setValue(key, offset)
            else:
                self._settings.remove(key)

    def zoomIn(self, steps=1):
        self._zoom_steps(steps)

    def zoomOut(self, steps=1):
        self._zoom_steps(-steps)

    def _zoom_steps(self, steps):
        self.set_zoom_offset(self.zoom_offset() + steps)

    def setHtml(self, html):
        self._cancel_loading()
        # Positions from the old document mean nothing in the new one
        self._clear_hover()
        self._span_cache = None
        self._restore_zoom()
        for future in self._diagrams:
            self.destroyed.disconnect(future.cancel)
            future.cancel()
        self._diagrams.clear()
        self._diagram_svgs.clear()
        self._diagram_images.clear()
        self._page += 1
        self._redraw_timer.stop()
        for future in self._redraws:
            future.cancel()
        self._redraws.clear()
        self._redrawing.clear()
        self._release_diagram_resources()
        self._spinner.stop()
        placeholders = {}

        def placeholder(match):
            marker = uuid4().hex
            placeholders[marker] = (html_text.unescape(match[2]), match[1])
            return f"<p>{marker}</p>"

        if 'data-mdview-mermaid=' in html:
            html = DIAGRAM_BLOCK.sub(placeholder, html)
        super().setHtml(html)
        self._hover_code = self._copied_code = self._button_press = None
        self._code_blocks = find_code_blocks(self.document())
        pad_code_blocks(self.document(), self._code_blocks)
        self._color_list_markers()
        # Qt lays a page out in steps, and these edits interrupt it: on a page
        # already showing, the text after the last edit would never be laid
        # out, and so not drawn. This has Qt start over on the whole page.
        self.document().markContentsDirty(0, self.document().characterCount())
        if placeholders:
            from .mermaid import load_diagram, worker
            document = self.document()
            blank = QImage(1, 1, QImage.Format.Format_ARGB32)
            blank.fill(Qt.GlobalColor.transparent)
            document.addResource(QTextDocument.ResourceType.ImageResource.value,
                                 QUrl(PENDING_IMAGE), blank)
            search_from = QTextCursor(document)
            for marker, (source, theme) in placeholders.items():
                cursor = document.find(marker, search_from)
                if cursor.isNull():
                    continue
                stand_in = QTextImageFormat()
                stand_in.setName(PENDING_IMAGE)
                stand_in.setProperty(DIAGRAM_PENDING, True)
                cursor.insertImage(stand_in)
                search_from = QTextCursor(cursor)
                pending = self._select_image(cursor)
                self._fit_diagram(pending)
                future = worker.submit(load_diagram, source, theme, self._diagram_fit(pending))
                self._diagrams[future] = (pending, source)
                self.destroyed.connect(future.cancel)
                future.add_done_callback(self._diagram_completion.notify)
            if self._diagrams:
                self._spinner.start()

    def _select_image(self, cursor):
        """A selection over the image just before cursor.

        It keeps tracking the image as diagrams above it finish and change
        the text before it.
        """
        placed = QTextCursor(self.document())
        placed.setPosition(cursor.position() - 1)
        placed.setPosition(cursor.position(), QTextCursor.MoveMode.KeepAnchor)
        return placed

    def _diagram_ready(self, future):
        pending = self._diagrams.pop(future, None)
        if pending is None:
            return  # The document or theme changed while it rendered.
        self.destroyed.disconnect(future.cancel)
        if not self._diagrams:
            self._spinner.stop()
        cursor, source = pending
        # Repaint where the card was, in case the replacement is smaller
        for rect in self._pending_rects([cursor]):
            self.viewport().update(rect.adjusted(-2, -2, 2, 2))
        try:
            diagram = future.result()
        # Any failure, not just the expected ones: an exception escaping a
        # Qt slot aborts the whole app under PyQt6
        except Exception as error:
            cursor.insertHtml(f"<i>{html_text.escape(str(error))}</i>"
                              f"<pre>{html_text.escape(source.rstrip())}</pre>")
            return
        file = str(diagram.path)
        self._diagram_svgs[file] = diagram.svg
        url = f"mdview-diagram:{len(self._diagram_images)}"
        self._diagram_resources = max(self._diagram_resources, len(self._diagram_images) + 1)
        picture = diagram.image
        picture.setDevicePixelRatio(self.viewport().devicePixelRatioF())
        self.document().addResource(QTextDocument.ResourceType.ImageResource.value,
                                    QUrl(url), picture)
        image = QTextImageFormat()
        image.setName(url)
        image.setProperty(DIAGRAM_FILE, file)
        image.setProperty(DIAGRAM_WIDTH, diagram.width)
        image.setProperty(DIAGRAM_HEIGHT, diagram.height)
        image.setProperty(DIAGRAM_PIXELS, picture.width())
        image.setProperty(DIAGRAM_SOURCE, source)
        cursor.insertImage(image)
        centred = QTextBlockFormat()
        centred.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        cursor.mergeBlockFormat(centred)
        placed = self._select_image(cursor)
        self._diagram_images.append(placed)
        self._fit_diagram(placed)

    def _release_diagram_resources(self):
        """Empty the images the last page's diagrams left in the document."""
        document = self.document()
        for index in range(self._diagram_resources):
            document.addResource(QTextDocument.ResourceType.ImageResource.value,
                                 QUrl(f"mdview-diagram:{index}"), QImage())
        self._diagram_resources = 0

    def _fit_diagrams(self):
        for placed in self._diagram_images:
            self._fit_diagram(placed)
        for placed, _ in self._diagrams.values():
            self._fit_diagram(placed)

    def _diagram_room(self, placed):
        """The width of the text column where the image placed selects sits."""
        document = self.document()
        frame = document.rootFrame().frameFormat()
        block = placed.block().blockFormat()
        return max(1, self.viewport().width() - 2 * document.documentMargin()
                   - frame.leftMargin() - frame.rightMargin()
                   - 2 * frame.padding() - 2 * frame.border()
                   - block.leftMargin() - block.rightMargin()
                   - block.indent() * document.indentWidth())

    def _zoom(self):
        return self.font().pointSizeF() / SCALE_POINTS

    def _diagram_fit(self, placed):
        """The zoom, in device pixels, to first draw a diagram at, from its
        natural size: called on a worker thread, so it reads only values
        taken now."""
        room, zoom = self._diagram_room(placed), self._zoom()
        ratio = self.viewport().devicePixelRatioF()
        return lambda width, height: min(zoom, room / width) * ratio

    def _fit_diagram(self, placed):
        """Size a diagram to the zoom, shrinking it to fit the text column.

        Qt's rich text can't scroll a block sideways, so a wide diagram would
        otherwise widen the whole page and scroll every line horizontally.
        The layout changes at once; a picture of the new size follows when
        resizing pauses.
        """
        image = placed.charFormat().toImageFormat()
        if not image.isValid():
            return
        room, zoom = self._diagram_room(placed), self._zoom()
        if image.boolProperty(DIAGRAM_PENDING):
            # The loading card spans the text column at a fixed height
            width, height = room, PENDING_HEIGHT * zoom
        else:
            natural, tall = image.property(DIAGRAM_WIDTH), image.property(DIAGRAM_HEIGHT)
            if not natural or not tall:
                return
            scale = min(zoom, room / natural)
            width, height = natural * scale, tall * scale
            if not self._drawn_at(image, self._diagram_pixels(width)):
                self._redraw_timer.start()
        if abs(image.width() - width) < 0.5 and abs(image.height() - height) < 0.5:
            return
        image.setWidth(width)
        image.setHeight(height)
        placed.setCharFormat(image)

    def _diagram_pixels(self, width):
        return max(1, round(width * self.viewport().devicePixelRatioF()))

    @staticmethod
    def _drawn_at(image, pixels):
        # Within a pixel: resvg rounds sizes its own way
        return abs(image.intProperty(DIAGRAM_PIXELS) - pixels) <= 1

    def _redraw_diagrams(self):
        """Draw each diagram whose picture no longer matches its size again.

        Drawing from the SVG at the exact size is sharper than shrinking a
        large picture, and leaves only the picture on screen in memory.
        """
        from .mermaid import draw_image, worker
        ratio = self.viewport().devicePixelRatioF()
        for placed in self._diagram_images:
            image = placed.charFormat().toImageFormat()
            pixels = self._diagram_pixels(image.width())
            name = image.name()
            if self._drawn_at(image, pixels) or self._redrawing.get(name) == pixels:
                continue
            svg = self._diagram_svgs.get(image.stringProperty(DIAGRAM_FILE))
            if svg is None:
                continue
            future = worker.submit(draw_image, svg, pixels / image.property(DIAGRAM_WIDTH))
            self._redrawing[name] = pixels
            self._redraws[future] = (placed, pixels, ratio, self._page)
            future.add_done_callback(self._redraw_completion.notify)

    def _redraw_ready(self, future):
        request = self._redraws.pop(future, None)
        if request is None:
            return
        placed, pixels, ratio, page = request
        if page != self._page:
            return
        image = placed.charFormat().toImageFormat()
        name = image.name()
        if self._redrawing.get(name) == pixels:
            del self._redrawing[name]
        try:
            picture = future.result()
        except Exception:
            return  # Keep the stretched picture; an error escaping a slot aborts the app
        if (not image.isValid() or ratio != self.viewport().devicePixelRatioF()
                or self._diagram_pixels(image.width()) != pixels):
            return  # Resized again meanwhile: a newer redraw is coming
        picture.setDevicePixelRatio(ratio)
        self.document().addResource(QTextDocument.ResourceType.ImageResource.value,
                                    QUrl(name), picture)
        image.setProperty(DIAGRAM_PIXELS, pixels)
        placed.setCharFormat(image)

    def contextMenuEvent(self, event):
        self.finish_loading()
        standard = self.createStandardContextMenu(event.pos())
        for action in standard.actions():
            action.setIcon(QIcon())
        menu = ContextMenu(self)
        self._add_code_actions(menu, event.pos())
        diagram = self.diagram_at(event.pos())
        if diagram is not None:
            pos = event.pos()
            copy_image = menu.addAction("Copy Image")
            copy_image.triggered.connect(
                lambda: self.copy_diagram_image(diagram)
                and show_toast(self.viewport(), "Image copied", pos))
            copy_source = menu.addAction("Copy Mermaid Source")
            source = diagram.stringProperty(DIAGRAM_SOURCE)
            copy_source.triggered.connect(
                lambda: (QApplication.clipboard().setText(source),
                         self._show_copied_toast(pos)))
            menu.addSeparator()
        menu.addActions(standard.actions())
        menu.addSeparator()
        copy_all = menu.addAction("Copy All")
        copy_all.setEnabled(not self.document().isEmpty())
        copy_all.triggered.connect(
            lambda: QApplication.clipboard().setText(self.toPlainText()))
        menu.exec(event.globalPos())
        standard.deleteLater()

    def _add_code_actions(self, menu, pos):
        """Copy the code block under `pos`. An env block gets no entries: its
        hover highlight already shows what a click copies."""
        index = self.code_block_at(pos)
        if index is None:
            return
        code = self._code_blocks[index]
        if code.assignments:
            return
        text = block_text(self.document(), code)
        menu.addAction("Copy Code Block").triggered.connect(
            lambda: self._copy(text, pos, "Code block copied"))
        menu.addSeparator()

    def _copy(self, text, pos, label=None):
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return
        clipboard.setText(text)
        if label:
            show_toast(self.viewport(), label, pos)
        else:
            self._show_copied_toast(pos, text)

    def mouseMoveEvent(self, event):
        # The base class resets the cursor (I-beam / hand over links) on
        # every move, so re-apply the pointer when hovering copyable code
        super().mouseMoveEvent(event)
        if not event.buttons():
            viewport = self.viewport()
            if viewport is None:
                return
            pos = event.position().toPoint()
            self._set_hover_code(self.code_block_at(pos))
            self._set_hover_row(self.table_row_at(pos))
            on_button = self.copy_button_at(pos) is not None
            if on_button != self._over_button:
                # The button is lit while the pointer is on it
                self._over_button = on_button
                viewport.update()
            target = None if on_button else self._copy_target_at(pos)
            self._set_code_highlight(target[0] if target else None)
            self._show_copy_hint(target, event.globalPosition().toPoint())
            if target is not None or on_button:
                viewport.setCursor(Qt.CursorShape.PointingHandCursor)
            elif not self.anchorAt(pos):
                # Links keep the hand cursor set by the base class
                viewport.setCursor(Qt.CursorShape.IBeamCursor)

    def leaveEvent(self, event):
        self._clear_hover()
        super().leaveEvent(event)

    def viewportEvent(self, event):
        # The pointer leaves the viewport, not the widget, so the widget's
        # own leaveEvent alone would strand the highlight on screen
        if event.type() in (QEvent.Type.Leave, QEvent.Type.WindowDeactivate):
            self._clear_hover()
        return super().viewportEvent(event)

    def wheelEvent(self, event):
        # The text moves out from under a stationary pointer
        self._clear_hover()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            # Qt's own Ctrl+wheel zoom re-lays out the document on every
            # event, which a touchpad sends dozens of per swipe
            self._wheel_zoom.add(event)
            event.accept()
            return
        super().wheelEvent(event)

    def _show_copy_hint(self, target, global_pos):
        """Spell out what a copy link will copy; its label doesn't say."""
        # Driven with showText rather than a tooltip property: a property only
        # decides what the NEXT tooltip says, leaving the visible one on screen
        hint = None
        if target is not None and target[1] != target[0].text():
            hint = target[1]
        if hint is None:
            QToolTip.hideText()
            return
        rects = self._hover_rects()
        # Qt hides the hint by itself once the pointer leaves this rect
        QToolTip.showText(global_pos, hint, self.viewport(),
                          rects[0] if rects else QRect())

    def _clear_hover(self):
        self._set_code_highlight(None)
        self._set_hover_code(None)
        self._set_hover_row(None)
        QToolTip.hideText()

    # --- Code blocks ---

    def _hide_stray_scroll(self, _minimum, maximum):
        stray = 0 < maximum <= STRAY_WIDTH
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff if stray
            else Qt.ScrollBarPolicy.ScrollBarAsNeeded)

    def apply_code_colors(self, border, icon, chip=None):
        """The outline of code blocks' boxes, the copy button's icon colour,
        and the chip behind inline code."""
        self.code_colors = (QColor(border), QColor(icon))
        self.chip_color = QColor(chip) if chip else None
        viewport = self.viewport()
        if viewport is not None:
            viewport.update()

    def code_rects(self):
        """Each code block's box, in document coordinates."""
        if self._code_rects is None:
            document = self.document()
            layout = document.documentLayout()
            rects = []
            for code in self._code_blocks:
                first = document.findBlockByNumber(code.first)
                last = document.findBlockByNumber(code.last)
                top = layout.blockBoundingRect(first)
                bottom = layout.blockBoundingRect(last)
                # The block's rect starts at the block's left but is only as
                # wide as its text, between the margins the padding is in
                left = top.left() + first.blockFormat().leftMargin() - CODE_PADDING
                rects.append(QRectF(left, top.top() - CODE_PADDING,
                                    top.width() + 2 * CODE_PADDING,
                                    bottom.bottom() - top.top() + 2 * CODE_PADDING))
            self._code_rects = rects
        return self._code_rects

    def _scroll_offset(self):
        return QPointF(-self.horizontalScrollBar().value(), -self.verticalScrollBar().value())

    def code_block_at(self, pos):
        """The index of the code block whose box holds viewport `pos`, or None."""
        point = QPointF(pos) - self._scroll_offset()
        for index, rect in enumerate(self.code_rects()):
            if rect.contains(point):
                return index
        return None

    def _copy_button_rect(self, index):
        rect = self.code_rects()[index].translated(self._scroll_offset())
        return QRectF(rect.right() - COPY_BUTTON_INSET - COPY_BUTTON,
                      rect.top() + COPY_BUTTON_INSET, COPY_BUTTON, COPY_BUTTON)

    def copy_button_at(self, pos):
        """The index of the code block whose copy button is at `pos`, or None."""
        index = self.code_block_at(pos)
        if index is not None and self._copy_button_rect(index).contains(QPointF(pos)):
            return index
        return None

    def _set_hover_code(self, index):
        if index == self._hover_code:
            return
        self._hover_code = index
        viewport = self.viewport()
        if viewport is not None:
            viewport.update()

    def _end_copied(self):
        self._copied_code = None
        viewport = self.viewport()
        if viewport is not None:
            viewport.update()

    def copy_code_block(self, index, pos=None):
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return
        clipboard.setText(block_text(self.document(), self._code_blocks[index]))
        # The button says it worked, for a moment
        self._copied_code = index
        self._copied_timer.start()
        if pos is not None:
            show_toast(self.viewport(), "Code block copied", pos)
        self.viewport().update()

    def _assignment_target_at(self, pos):
        """In a block of KEY=value lines: the key, value or whole line under
        `pos`, as (CopySpan, text to copy), or None."""
        index = self.code_block_at(pos)
        if index is None or not self._code_blocks[index].assignments:
            return None
        code = self._code_blocks[index]
        cursor = self.cursorForPosition(pos)
        block = cursor.block()
        if not code.first <= block.blockNumber() <= code.last:
            return None
        # Only a pointer on the line's own height: cursorForPosition snaps
        # from the padding to the nearest line
        line_box = self.document().documentLayout().blockBoundingRect(block).translated(
            self._scroll_offset())
        if not line_box.top() <= pos.y() <= line_box.bottom():
            return None
        text = line_text(block)
        parts = parse_assignment(text)
        if parts is None:
            return None
        start = block.position()
        spans = [CopySpan(start + parts.key_start, parts.key_end - parts.key_start,
                          parts.key)]
        if parts.value:
            spans.append(CopySpan(start + parts.value_start,
                                  parts.value_end - parts.value_start,
                                  parts.value))
        for span in spans:
            if any(rect.contains(pos) for rect in
                   self._span_rects(span.position(), span.length(), padding=1)):
                return span, span.text()
        stripped = text.strip()
        lead = len(text) - len(text.lstrip())
        line = CopySpan(start + lead, len(stripped), stripped)
        return line, stripped

    def _paint_code_boxes(self, painter):
        offset = self._scroll_offset()
        visible = QRectF(self.viewport().rect())
        border = self.code_colors[0] if self.code_colors else None
        for code, rect in zip(self._code_blocks, self.code_rects()):
            rect = rect.translated(offset)
            if not rect.intersects(visible):
                continue
            painter.setBrush(code.background)
            painter.setPen(QPen(border, 1) if border is not None else Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), CODE_RADIUS, CODE_RADIUS)

    def _visible_blocks(self):
        """The text blocks on screen, without walking the whole document."""
        cursor = self.cursorForPosition(QPoint(0, 0))
        table = cursor.currentTable()
        if table is not None:
            # Cells of a row are side by side: start from its first one
            row = table.cellAt(cursor).row()
            cursor = table.cellAt(row, 0).firstCursorPosition()
        layout = self.document().documentLayout()
        bottom = self.verticalScrollBar().value() + self.viewport().height()
        block = cursor.block()
        while block.isValid():
            if layout.blockBoundingRect(block).top() > bottom:
                cursor = QTextCursor(block)
                table = cursor.currentTable()
                # Past the bottom in one cell, the next may still be in view
                if (table is None or table.cellAt(cursor).firstCursorPosition().block() == block):
                    return
            yield block
            block = block.next()

    def inline_code_rects(self):
        """The chip behind each piece of inline code on screen, one per line
        it wraps over, in viewport coordinates."""
        offset = self._scroll_offset()
        document_layout = self.document().documentLayout()
        pad_x, pad_y = CHIP_PADDING
        rects = []
        for block in self._visible_blocks():
            it = block.begin()
            while not it.atEnd():
                fragment = it.fragment()
                it += 1
                fmt = fragment.charFormat()
                if not self._is_inline_code(fmt):
                    continue
                start = fragment.position() - block.position()
                end = start + fragment.length()
                metrics = QFontMetricsF(fmt.font())
                origin = document_layout.blockBoundingRect(block).topLeft() + offset
                layout = block.layout()
                for number in range(layout.lineCount()):
                    line = layout.lineAt(number)
                    first = max(start, line.textStart())
                    last = min(end, line.textStart() + line.textLength())
                    if first >= last:
                        continue
                    left, right = line.cursorToX(first)[0], line.cursorToX(last)[0]
                    top = line.y() + line.ascent() - metrics.ascent()
                    rects.append(QRectF(left, top, right - left, metrics.height())
                                 .translated(origin).adjusted(-pad_x, -pad_y, pad_x, pad_y))
        return rects

    def quote_bars(self):
        """The bar beside each quote on screen, in viewport coordinates."""
        offset = self._scroll_offset()
        layout = self.document().documentLayout()
        bars = []
        previous = None
        for block in self._visible_blocks():
            fmt = block.blockFormat()
            # The nearly clear background markdown_css gives a quote
            if (fmt.background().style() == Qt.BrushStyle.NoBrush
                    or fmt.background().color().alpha() > 10):
                continue
            rect = layout.blockBoundingRect(block).translated(offset)
            left = rect.left() + fmt.leftMargin() - QUOTE_GAP
            bar = QRectF(left, rect.top(), QUOTE_BAR, rect.height())
            # One bar for the whole quote, over the gaps between paragraphs
            if bars and previous == block.blockNumber() - 1 and bars[-1].left() == left:
                bars[-1] = bars[-1].united(bar)
            else:
                bars.append(bar)
            previous = block.blockNumber()
        return bars

    def _paint_quote_bars(self, painter):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.marker_color or QColor(self.code_hover_color))
        for bar in self.quote_bars():
            painter.drawRoundedRect(bar, QUOTE_BAR / 2, QUOTE_BAR / 2)

    def _paint_chips(self, painter):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.chip_color)
        for rect in self.inline_code_rects():
            painter.drawRoundedRect(rect, CHIP_RADIUS, CHIP_RADIUS)

    def _paint_copy_button(self, painter):
        index = self._copied_code if self._copied_code is not None else self._hover_code
        if index is None or index >= len(self._code_blocks):
            return
        border, icon_color = self.code_colors or (QColor("#d0d0d0"), QColor("#616161"))
        rect = self._copy_button_rect(index)
        cursor = self.viewport().mapFromGlobal(self.cursor().pos())
        hovered = rect.contains(QPointF(cursor))
        fill = QColor(self._code_blocks[index].background)
        if hovered:
            fill = fill.darker(108) if fill.lightness() > 128 else fill.lighter(140)
        painter.setBrush(fill)
        painter.setPen(QPen(border, 1))
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        copied = index == self._copied_code
        color = QColor(self.code_hover_color) if copied else icon_color
        icon = svg_icon("check" if copied else "copy", color.name(), COPY_ICON)
        inset = (COPY_BUTTON - COPY_ICON) / 2
        icon.paint(painter, rect.adjusted(inset, inset, -inset, -inset).toAlignedRect())

    def apply_hover_colors(self, color):
        self.code_hover_color = color
        # Drop any highlight drawn in the old theme's colour
        self._set_code_highlight(None)

    def apply_marker_color(self, color, bullet=None):
        """The accent (diagram spinners) and the colour list bullets and
        numbers are drawn in, which defaults to the accent.

        Numbers take it when the page is next set: a theme change renders
        every page again, so colouring the outgoing one would be wasted."""
        self.marker_color = QColor(color)
        self.bullet_color = QColor(bullet or color)

    def _color_list_markers(self):
        # Qt draws a list item's bullet or number in the block's char format,
        # which the item's text does not use: colouring it tints the marker
        # alone. CSS can't reach it, as there is no ::marker in Qt rich text.
        # Bullets are taken away from Qt and painted by _paint_bullets.
        if self.bullet_color is None:
            return
        brush = QBrush(self.bullet_color)
        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        block = self.document().begin()
        while block.isValid():
            text_list = block.textList()
            if text_list is not None:
                list_format = text_list.format()
                if list_format.style() in BULLET_STYLES:
                    list_format.setProperty(PAINTED_BULLET, list_format.style().value)
                    list_format.setProperty(QTextFormat.Property.ListStyle.value, NO_LIST_STYLE)
                    text_list.setFormat(list_format)
                elif not list_format.hasProperty(PAINTED_BULLET):
                    fmt = block.charFormat()
                    fmt.setForeground(brush)
                    cursor.setPosition(block.position())
                    cursor.setBlockCharFormat(fmt)
            block = block.next()
        cursor.endEditBlock()

    def createMimeDataFromSelection(self):
        """Copied lists get back the bullets _color_list_markers took away."""
        mime = super().createMimeDataFromSelection()
        document = QTextDocument()
        QTextCursor(document).insertFragment(self.textCursor().selection())
        restored = False
        block = document.begin()
        while block.isValid():
            text_list = block.textList()
            if text_list is not None and text_list.format().hasProperty(PAINTED_BULLET):
                fmt = text_list.format()
                fmt.setStyle(QTextListFormat.Style(fmt.intProperty(PAINTED_BULLET)))
                fmt.clearProperty(PAINTED_BULLET)
                text_list.setFormat(fmt)
                restored = True
            block = block.next()
        if not restored:
            return mime
        # A new one: Qt's fills itself in when first read, over anything set
        whole = QTextDocumentFragment(document)
        copied = QMimeData()
        copied.setText(mime.text())
        copied.setHtml(whole.toHtml())
        copied.setData("text/markdown", whole.toMarkdown().encode())
        return copied

    def apply_table_colors(self, background, border, column_line=None,
                           row_line=None, hover=None):
        """The page colour and outline the rounded table corners are drawn in,
        and the lines and row highlight inside the table."""
        self.table_colors = (QColor(background), QColor(border))
        self.table_line_colors = (QColor(column_line or border), QColor(row_line or border),
                                  QColor(hover or border))
        viewport = self.viewport()
        if viewport is not None:
            viewport.update()

    def apply_heading_colors(self, h1, h2):
        """The colours of the rules painted under h1 and h2 headings."""
        self.heading_colors = {1: QColor(h1), 2: QColor(h2)}
        viewport = self.viewport()
        if viewport is not None:
            viewport.update()

    def _update_column(self):
        # The whole widget's width, so the column doesn't shift when the
        # scroll bar comes and goes
        room = self.contentsRect().width()
        side = max(GUTTER, (room - COLUMN_WIDTH * self._zoom()) / 2)
        side = max(0, round(side - self.document().documentMargin()))
        margins = self.viewportMargins()
        if margins.left() != side or margins.right() != side:
            self.setViewportMargins(side, 0, side, 0)

    def _tables(self, frame):
        for child in frame.childFrames():
            if isinstance(child, QTextTable):
                yield child
            yield from self._tables(child)

    @staticmethod
    def _table_shape(table, layout):
        """The table's outer border box, the x of each line between columns and
        the y of each line between rows, in document coordinates.

        Built from the edge cells' text: frameBoundingRect reports the first
        cell's content position and counts the margins, not the drawn box.
        """
        rows, columns = table.rows(), table.columns()
        if not rows or not columns:
            return None
        # Room for the outline painted around the cells
        border = TABLE_BORDER

        def edges(cell):
            fmt = cell.format().toTableCellFormat()
            first = layout.blockBoundingRect(cell.firstCursorPosition().block())
            last = layout.blockBoundingRect(cell.lastCursorPosition().block())
            return (first.left() - fmt.leftPadding(), first.top() - fmt.topPadding(),
                    last.right() + fmt.rightPadding(), last.bottom() + fmt.bottomPadding())

        cells = [[edges(table.cellAt(r, c)) for c in range(columns)] for r in range(rows)]
        left = min(e[0] for e in cells[0])
        top = min(e[1] for e in cells[0])
        right = max(e[2] for e in cells[0])
        bottom = max(e[3] for e in cells[-1])
        rect = QRectF(left - border, top - border,
                      right - left + 2 * border, bottom - top + 2 * border)
        # A row starts where its tallest cell does: shorter cells are centred
        return (rect, [e[0] for e in cells[0][1:]],
                [min(e[1] for e in row) for row in cells[1:]])

    def _forget_layout(self, *_):
        self._tables_drawn = None
        self._hover_row = None
        self._heading_rules = None
        self._bullets = None
        self._span_cache = None
        self._code_rects = None

    def event(self, event):
        result = super().event(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange and hasattr(self, "_diagram_images"):
            self._fit_diagrams()
        return result

    def resizeEvent(self, event):
        # A new width reflows every table
        self._forget_layout()
        self._update_column()
        super().resizeEvent(event)
        self._fit_diagrams()

    def table_shapes(self):
        if self._tables_drawn is None:
            layout = self.document().documentLayout()
            shapes = (self._table_shape(table, layout)
                      for table in self._tables(self.document().rootFrame()))
            self._tables_drawn = [shape for shape in shapes if shape is not None]
        return self._tables_drawn

    def table_row_at(self, pos):
        """The body row under a viewport position, in document coordinates."""
        point = QPointF(pos.x() + self.horizontalScrollBar().value(),
                        pos.y() + self.verticalScrollBar().value())
        for rect, _, lines in self.table_shapes():
            if rect.contains(point):
                edges = lines + [rect.bottom() - TABLE_BORDER]
                for top, bottom in zip(edges, edges[1:]):
                    if top <= point.y() < bottom:
                        return QRectF(rect.left(), top, rect.width(), bottom - top)
        return None

    def _set_hover_row(self, row):
        if row != self._hover_row:
            self._hover_row = row
            self.viewport().update()

    def heading_rules(self):
        """(level, y) of each rule under an h1 or h2, in document coordinates."""
        if self._heading_rules is None:
            rules = []
            block = self.document().begin()
            while block.isValid():
                level = block.blockFormat().headingLevel()
                layout = block.layout()
                if level in HEADING_RULES and layout is not None and layout.lineCount():
                    line = layout.lineAt(layout.lineCount() - 1)
                    gap = HEADING_RULES[level][1] * line.height()
                    rules.append((level, layout.position().y() + line.y() + line.height() + gap))
                block = block.next()
            self._heading_rules = rules
        return self._heading_rules

    def bullets(self):
        """(style, centre, diameter) of each bullet, in document coordinates."""
        if self._bullets is None:
            bullets = []
            block = self.document().begin()
            while block.isValid():
                text_list = block.textList()
                layout = block.layout()
                if (text_list is not None and text_list.format().hasProperty(PAINTED_BULLET)
                        and layout is not None and layout.lineCount()):
                    line = layout.lineAt(0)
                    # The text's own font, so the bullet scales with zoom
                    metrics = QFontMetricsF(QTextCursor(block).charFormat().font())
                    height = metrics.height()
                    size = max(4.0, round(height * BULLET_SIZE))
                    left = layout.position().x() + line.naturalTextRect().left()
                    # Centred on the x-height of the first line
                    middle = (layout.position().y() + line.y() + line.ascent()
                              - metrics.xHeight() / 2)
                    centre = QPointF(left - height * BULLET_GAP - size / 2, middle)
                    style = QTextListFormat.Style(text_list.format().intProperty(PAINTED_BULLET))
                    bullets.append((style, centre, size))
                block = block.next()
            self._bullets = bullets
        return self._bullets

    def _paint_bullets(self, painter):
        offset = QPointF(-self.horizontalScrollBar().value(), -self.verticalScrollBar().value())
        height = self.viewport().height()
        for style, centre, size in self.bullets():
            centre = centre + offset
            if centre.y() < -size or centre.y() > height + size:
                continue
            rect = QRectF(centre.x() - size / 2, centre.y() - size / 2, size, size)
            if style == QTextListFormat.Style.ListCircle:
                painter.setPen(QPen(self.bullet_color, 1.2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(rect.adjusted(0.6, 0.6, -0.6, -0.6))
            elif style == QTextListFormat.Style.ListSquare:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(self.bullet_color)
                painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 1, 1)
            else:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(self.bullet_color)
                painter.drawEllipse(rect)

    def _paint_heading_rules(self, painter):
        margin = self.document().documentMargin()
        left = margin - self.horizontalScrollBar().value()
        width = self.document().textWidth() - 2 * margin
        scroll = self.verticalScrollBar().value()
        height = self.viewport().height()
        for level, y in self.heading_rules():
            y = round(y - scroll)
            if y < -4 or y > height + 4:
                continue
            thickness = HEADING_RULES[level][0]
            painter.fillRect(QRectF(left, y, width, thickness), self.heading_colors[level])

    def _paint_table_corners(self, painter):
        """Round each table off: mask its square corners with the page colour,
        then draw the outline again as a rounded rectangle."""
        offset = (-self.horizontalScrollBar().value(), -self.verticalScrollBar().value())
        visible = QRectF(self.viewport().rect())
        background, border = self.table_colors
        half = TABLE_BORDER / 2
        column_line, row_line, hover = self.table_line_colors
        for rect, columns, rows in self.table_shapes():
            rect = rect.translated(*offset)
            if not rect.intersects(visible):
                continue
            inner = rect.adjusted(half, half, -half, -half)
            if self._hover_row is not None:
                row = self._hover_row.translated(*offset).intersected(inner)
                if not row.isEmpty():
                    # Laid over the text, so only a faint tint of the accent
                    wash = QColor(hover)
                    wash.setAlpha(HOVER_ROW_ALPHA)
                    painter.fillRect(row, wash)
            for y in rows:
                painter.fillRect(QRectF(inner.left(), round(y + offset[1]), inner.width(), 1),
                                 row_line)
            for x in columns:
                painter.fillRect(QRectF(round(x + offset[0]), inner.top(), 1, inner.height()),
                                 column_line)
            rounded = QPainterPath()
            rounded.addRoundedRect(rect.adjusted(half, half, -half, -half),
                                   TABLE_RADIUS, TABLE_RADIUS)
            outside = QPainterPath()
            outside.addRect(rect.adjusted(-1, -1, 1, 1))
            painter.fillPath(outside.subtracted(rounded), background)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(border, TABLE_BORDER))
            painter.drawPath(rounded)

    def _set_code_highlight(self, frag):
        """Mark the inline code under the pointer, so a click is never blind."""
        key = None if frag is None else (frag.position(), frag.length())
        if key == self._hover_frag:
            return
        self._hover_frag = key
        viewport = self.viewport()
        if viewport is not None:
            viewport.update()

    def _span_rects(self, start, length, padding=0):
        """Where a run of characters is actually drawn, one rect per line."""
        # Viewport coordinates, so the scroll position is part of the key
        key = (start, length, self.horizontalScrollBar().value(),
               self.verticalScrollBar().value())
        if self._span_cache is None or self._span_cache[0] != key:
            cursor = QTextCursor(self.document())
            rects = []
            for position in range(start, start + length + 1):
                cursor.setPosition(position)
                rect = QRect(self.cursorRect(cursor))
                # A wrapped span needs one rect per line, not one box spanning
                # the gap between them
                if rects and abs(rects[-1].top() - rect.top()) <= 1:
                    rects[-1] = rects[-1].united(rect)
                else:
                    rects.append(rect)
            self._span_cache = (key, rects)
        return [r.adjusted(-padding, -1, padding, 1) for r in self._span_cache[1]]

    def _hover_rects(self):
        """The hovered span's rectangle per line it occupies."""
        if self._hover_frag is None:
            return []
        return self._span_rects(*self._hover_frag, padding=3)

    def _pending_rects(self, cursors=None):
        """Viewport rectangles of the loading cards for diagrams still rendering."""
        if cursors is None:
            cursors = [cursor for cursor, _ in self._diagrams.values()]
        rects = []
        for cursor in cursors:
            if cursor.charFormat().boolProperty(DIAGRAM_PENDING):
                rect = self._image_rect(cursor)
                if rect is not None:
                    rects.append(rect)
        return rects

    def _image_rect(self, cursor):
        """Where the image cursor selects is drawn, in viewport coordinates."""
        image = cursor.charFormat().toImageFormat()
        block = cursor.block()
        position = cursor.selectionStart() - block.position()
        line = block.layout().lineForTextPosition(position)
        if not image.isValid() or not line.isValid():
            return None
        top_left = self.document().documentLayout().blockBoundingRect(block).topLeft() + QPointF(
            line.cursorToX(position)[0], line.y() + line.ascent() - image.height())
        offset = QPointF(self.horizontalScrollBar().value(), self.verticalScrollBar().value())
        return QRectF(top_left - offset, QSizeF(image.width(), image.height())).toAlignedRect()

    def diagram_at(self, pos):
        """The rendered diagram's image format under viewport pos, or None."""
        for placed in self._diagram_images:
            rect = self._image_rect(placed)
            if rect is not None and rect.contains(pos):
                return placed.charFormat().toImageFormat()
        return None

    def copy_diagram_image(self, image):
        """Put the diagram on the clipboard at full resolution.

        It is drawn on a transparent background, so it gets the page colour:
        light dark-theme text would vanish if pasted onto a white page.
        """
        from .mermaid import SCALE, draw_image
        svg = self._diagram_svgs.get(image.stringProperty(DIAGRAM_FILE))
        if svg is None:
            return False
        try:
            picture = draw_image(svg, SCALE)
        except Exception:
            return False
        background = self.table_colors[0] if self.table_colors else QColor("#ffffff")
        flat = QImage(picture.size(), QImage.Format.Format_ARGB32)
        flat.fill(background)
        painter = QPainter(flat)
        painter.drawImage(0, 0, picture)
        painter.end()
        QApplication.clipboard().setImage(flat)
        return True

    def _spin(self):
        if not self._diagrams or not self.isVisible():
            return
        self._spinner_angle = (self._spinner_angle + 12) % 360
        viewport = self.viewport()
        visible = viewport.rect()
        for rect in self._pending_rects():
            if rect.intersects(visible):
                viewport.update(rect)

    def _paint_pending(self, painter):
        """A card with a spinner where each diagram will appear."""
        background, border = self.table_colors or (QColor("#ffffff"), QColor("#d0d0d0"))
        dark = background.lightness() < 128
        fill = QColor("#262626" if dark else "#f6f8fa")
        muted = QColor("#9d9d9d" if dark else "#616161")
        accent = QColor(self.marker_color or "#0078d4")
        track = QColor(accent)
        track.setAlpha(50)
        font = self.font()
        visible = self.viewport().rect()
        for rect in self._pending_rects():
            if not rect.intersects(visible):
                continue
            card = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
            painter.setPen(QPen(border, 1, Qt.PenStyle.DashLine))
            painter.setBrush(fill)
            painter.drawRoundedRect(card, 8, 8)
            centre = card.center() - QPointF(0, 12)
            ring = QRectF(centre.x() - SPINNER_RADIUS, centre.y() - SPINNER_RADIUS,
                          2 * SPINNER_RADIUS, 2 * SPINNER_RADIUS)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            pen = QPen(track, 2.5)
            painter.setPen(pen)
            painter.drawEllipse(ring)
            pen.setColor(accent)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            # Qt measures arcs in sixteenths of a degree, anticlockwise
            painter.drawArc(ring, -self._spinner_angle * 16, 100 * 16)
            painter.setFont(font)
            painter.setPen(muted)
            painter.drawText(QRectF(card.left(), ring.bottom() + 8, card.width(), 24),
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                             "Rendering diagram…")

    def paintEvent(self, event):
        viewport = self.viewport()
        if viewport is not None and (self._code_blocks or self.chip_color is not None):
            # Under the text: Qt draws the page with no background of its own
            painter = QPainter(viewport)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint_code_boxes(painter)
            if self.chip_color is not None:
                self._paint_chips(painter)
                self._paint_quote_bars(painter)
            painter.end()
        super().paintEvent(event)
        if viewport is None:
            return
        if self._hover_code is not None or self._copied_code is not None:
            painter = QPainter(viewport)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint_copy_button(painter)
            painter.end()
        if self._diagrams:
            painter = QPainter(viewport)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint_pending(painter)
            painter.end()
        if (self._hover_frag is None and self.table_colors is None
                and self.heading_colors is None and self.bullet_color is None):
            return
        painter = QPainter(viewport)
        if self.heading_colors is not None:
            # Crisp lines: drawn before antialiasing is turned on
            self._paint_heading_rules(painter)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.bullet_color is not None:
            self._paint_bullets(painter)
        if self.table_colors is not None:
            self._paint_table_corners(painter)
        if self._hover_frag is None:
            painter.end()
            return
        fill = QColor(self.code_hover_color)
        fill.setAlpha(HOVER_FILL_ALPHA)
        painter.setBrush(fill)
        painter.setPen(QPen(QColor(self.code_hover_color), 1))
        for rect in self._hover_rects():
            painter.drawRoundedRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5),
                                    HOVER_RADIUS, HOVER_RADIUS)
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            button = self.copy_button_at(pos)
            if button is not None:
                # The button's own click: no text selection starts under it
                self._button_press = button
                event.accept()
                return
            self._press_pos = pos
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._button_press is not None:
            pressed, self._button_press = self._button_press, None
            pos = event.position().toPoint()
            if event.button() == Qt.MouseButton.LeftButton and self.copy_button_at(pos) == pressed:
                self.copy_code_block(pressed)
            event.accept()
            return
        # Read the selection before the base class runs: clicking a link makes
        # it select the anchor's text, which would look like a drag-selection
        dragged = self.textCursor().hasSelection()
        super().mouseReleaseEvent(event)
        # Copy inline code on a plain click (not a drag-selection)
        if (event.button() == Qt.MouseButton.LeftButton
                and self._press_pos is not None
                and (event.position().toPoint() - self._press_pos).manhattanLength() < 4
                and not dragged):
            target = self._copy_target_at(event.position().toPoint())
            clipboard = QApplication.clipboard()
            if target is not None and clipboard is not None:
                clipboard.setText(target[1])
                # Drop the anchor selection Qt just made, so the chip keeps
                # showing its own hover highlight
                cursor = self.textCursor()
                cursor.clearSelection()
                self.setTextCursor(cursor)
                self._show_copied_toast(event.position().toPoint(), target[1])
        self._press_pos = None

    def _copy_target_at(self, pos):
        """The (fragment, text) a click at `pos` would copy, or None."""
        target = self._assignment_target_at(pos)
        if target is not None:
            return target
        # The cursor falls between two characters, and either may be the one
        # under the pointer. It also snaps to the nearest character, so the
        # blank rest of a line resolves to the code at its end: only a
        # pointer actually over the drawn text counts
        cursor = self.cursorForPosition(pos)
        for position in (cursor.position(), cursor.position() - 1):
            target = self._fragment_target_at(cursor.block(), position)
            if target is not None and any(
                    rect.contains(pos)
                    for rect in self._span_rects(target[0].position(),
                                                 target[0].length(), padding=1)):
                return target
        return None

    @staticmethod
    def _is_inline_code(fmt):
        """Inline code is monospace with a (nearly clear) background of its
        own; fenced code has the letter-spacing marker set on `pre code` in
        markdown_css instead."""
        if (fmt.background().style() == Qt.BrushStyle.NoBrush
                or fmt.hasProperty(QTextFormat.Property.FontLetterSpacing)):
            return False
        families = [str(f).lower() for f in (fmt.fontFamilies() or [])]
        code_fonts = (mono_family().lower(), MONO_FALLBACK)
        return any(f in code_fonts or 'mono' in f for f in families)

    def _fragment_target_at(self, block, position):
        """What the text fragment holding the character at `position` copies."""
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.contains(position):
                fmt = frag.charFormat()
                # Fenced code carries the letter-spacing marker set on
                # `pre code` in markdown_css — only inline code should copy
                if fmt.hasProperty(QTextFormat.Property.FontLetterSpacing):
                    return None
                if fmt.isAnchor():
                    href = fmt.anchorHref()
                    if href.startswith(COPY_SCHEME):
                        return frag, href[len(COPY_SCHEME):]
                    return None  # an ordinary link: let it navigate
                if self._is_inline_code(fmt):
                    return frag, frag.text()
                return None
            it += 1
        return None

    def _show_copied_toast(self, pos, text=None):
        viewport = self.viewport()
        if viewport is None:
            return
        label = "Copied!"
        if text:
            shown = text if len(text) <= 60 else text[:57] + "..."
            label = f"Copied: {shown}"
        show_toast(viewport, label, pos)
