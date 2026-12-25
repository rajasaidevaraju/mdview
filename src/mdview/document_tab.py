"""One open document: its rendered view and its raw-markdown editor."""

from PyQt6.QtCore import QDate, QFileInfo, QLocale, Qt, pyqtSignal
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import QStackedLayout, QWidget

from .browser import MarkdownBrowser, stored_zoom, zoom_key
from .editor import MarkdownEditor
from .highlighter import MarkdownHighlighter
from .styles import table_border_color
from .theme import theme_colors


class DocumentTab(QWidget):
    """A lightweight tab until its browser or editor is needed."""

    dirty_changed = pyqtSignal()
    preview_ready = pyqtSignal()

    def __init__(self, file_path, title, is_dark=True, *, colors=None, settings=None):
        super().__init__()
        self.settings = settings
        self.file_path = file_path
        self.title = title
        self.rendered = False
        self.mtime = None
        self.saved_version = None
        self.editor_version = None
        self.editing = False
        self.read_error = None
        self.rendered_source = None
        self.browser = None
        # Where a browser given up to save memory was scrolled to
        self.kept_scroll = 0
        # See MarkdownBrowser.open_document
        self.open_document = None
        self.editor = None
        self.highlighter = None
        self.colors = colors if colors is not None else theme_colors(is_dark)
        self.is_dark = is_dark
        self.stack = QStackedLayout(self)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self._dirty = False
        self._loading = False
        self._clean_text = ""
        self._clean_units = b""
        self._clean_prefix = self._clean_suffix = 0

    def ensure_browser(self):
        if self.browser is None:
            self.browser = MarkdownBrowser(self.file_path, settings=self.settings)
            self.browser.preview_ready.connect(self.preview_ready)
            self.browser.verticalScrollBar().setCursor(Qt.CursorShape.PointingHandCursor)
            self.browser.horizontalScrollBar().setCursor(Qt.CursorShape.PointingHandCursor)
            self.browser.open_document = self.open_document
            self.stack.addWidget(self.browser)
            if not self.editing:
                self.stack.setCurrentWidget(self.browser)
            self._style_browser()
        return self.browser

    def release_browser(self):
        """Give up the rendered page, to be rendered again when next shown."""
        if self.browser is None or self.editing:
            return
        browser, self.browser = self.browser, None
        self.kept_scroll = browser.verticalScrollBar().value()
        self.rendered = False
        self.rendered_source = None
        self.stack.removeWidget(browser)
        browser.hide()
        browser.deleteLater()

    def ensure_editor(self):
        if self.editor is None:
            self.editor = MarkdownEditor()
            self.stack.addWidget(self.editor)
            self._style_editor()
            document = self.editor.document()
            self.highlighter = MarkdownHighlighter(document, self.is_dark)
            document.contentsChange.connect(self._content_changed)
            self.editor.zoom_changed.connect(self._editor_zoomed)
        return self.editor

    def apply_theme(self, colors, is_dark):
        self.colors = colors
        self.is_dark = is_dark
        if self.browser is not None:
            self._style_browser()
        if self.editor is not None:
            self._style_editor()
            self.highlighter.set_theme(is_dark)

    def _style_browser(self):
        self.browser.apply_hover_colors(self.colors['accent'])
        self.browser.apply_marker_color(self.colors['accent'], self.colors['text_muted'])
        self.browser.apply_heading_colors(self.colors['table_border'], self.colors['table_border'])
        self.browser.apply_code_colors(self.colors['pre_border'], self.colors['text_muted'],
                                       self.colors['inline_code_bg'])
        self.browser.apply_table_colors(self.colors['html_bg'], table_border_color(self.is_dark),
            *(self.colors[key] for key in ('table_border', 'table_row_line', 'accent')))
        self.browser.setStyleSheet(
            f"QTextBrowser {{ background-color: {self.colors['html_bg']}; border: none; }}")

    def _style_editor(self):
        self.editor.setStyleSheet(f"""
            QPlainTextEdit {{
                background-color: {self.colors['html_bg']};
                color: {self.colors['html_text']};
                border: none;
                selection-background-color: {self.colors['selection_bg']};
                selection-color: white;
            }}
        """)
        self.editor.set_gutter_colors(self.colors['html_bg'],
                                      self.colors['text_disabled'],
                                      self.colors['html_text'])

    def _content_changed(self, position, _removed, added):
        if self._loading:
            return
        document = self.editor.document()
        length = document.characterCount() - 1
        # Qt offsets count UTF-16 units. Only the range between the known
        # unchanged prefix and suffix can differ from the saved snapshot.
        self._clean_prefix = min(self._clean_prefix, position, length)
        self._clean_suffix = min(self._clean_suffix, max(0, length - position - added))
        dirty = length * 2 != len(self._clean_units)
        if not dirty:
            start = self._clean_prefix
            end = max(start, length - self._clean_suffix)
            cursor = QTextCursor(document)
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            text = cursor.selectedText().translate(_PLAIN_TEXT)
            saved = self._clean_units[2 * start:2 * end]
            dirty = text.encode("utf-16-le", "surrogatepass") != saved
        if not dirty:
            self._clean_prefix = self._clean_suffix = length
        if dirty != self._dirty:
            self._dirty = dirty
            self.dirty_changed.emit()

    def hover_text(self):
        """When the file was created and last changed, for the tab's tooltip."""
        if self.file_path is None:
            return "Not saved yet"
        info = QFileInfo(self.file_path)
        if not info.exists():
            return ""
        lines = []
        # Not every filesystem records a creation time
        created = info.birthTime()
        if created.isValid():
            lines.append(f"Created: {friendly_time(created)}")
        lines.append(f"Last updated: {friendly_time(info.lastModified())}")
        if self._dirty:
            lines.append("Unsaved changes")
        return "\n".join(lines)

    def is_dirty(self):
        return self._dirty

    def mark_clean(self, text):
        self._clean_text = text
        self._clean_units = text.encode('utf-16-le', 'surrogatepass')
        self._clean_prefix = self._clean_suffix = len(self._clean_units) // 2
        if self._dirty:
            self._dirty = False
            self.dirty_changed.emit()

    def revert(self):
        self.set_editor_text(self._clean_text)

    def current_view(self):
        return self.editor if self.editing else self.browser

    def set_editing(self, editing):
        # Both views show the document at one zoom level: carry it across
        if editing:
            offset = (self.browser.zoom_offset() if self.browser is not None
                      else stored_zoom(self.settings, self.file_path))
            self.ensure_editor().set_zoom_offset(offset)
        elif self.editor is not None:
            self.ensure_browser().set_zoom_offset(self.editor.zoom_offset())
        self.editing = editing
        self.stack.setCurrentWidget(self.ensure_editor() if editing else self.ensure_browser())

    def zoom(self, steps):
        """Zoom whichever view is showing; the other follows it."""
        if self.editing:
            self.editor.zoom_by(steps)
        else:
            self.ensure_browser().zoomIn(steps)

    def reset_zoom(self):
        if self.editing:
            self.editor.zoom_by(-self.editor.zoom_offset())
        else:
            self.ensure_browser().set_zoom_offset(0)

    def _editor_zoomed(self):
        offset = self.editor.zoom_offset()
        if self.browser is not None:
            self.browser.set_zoom_offset(offset)
        elif self.file_path and self.settings is not None:
            key = zoom_key(self.file_path)
            if offset:
                self.settings.setValue(key, offset)
            else:
                self.settings.remove(key)

    def set_editor_text(self, text):
        editor = self.ensure_editor()
        if text == self._clean_text and not self._dirty:
            return
        self._loading = True
        try:
            editor.setPlainText(text)
            self.mark_clean(editor.toPlainText())
        finally:
            self._loading = False


def friendly_time(moment):
    """'Today, 14:32', 'Yesterday, 09:10' or '12 Dec 2026, 14:32'."""
    moment = moment.toLocalTime()
    locale = QLocale.system()
    time = locale.toString(moment.time(), QLocale.FormatType.ShortFormat)
    days_ago = moment.date().daysTo(QDate.currentDate())
    if days_ago == 0:
        day = "Today"
    elif days_ago == 1:
        day = "Yesterday"
    else:
        day = locale.toString(moment.date(), "d MMM yyyy")
    return f"{day}, {time}"


# Match QTextDocument.toPlainText() for selected text.
_PLAIN_TEXT = str.maketrans({'\u2029': '\n', '\u2028': '\n', '\xa0': ' '})
