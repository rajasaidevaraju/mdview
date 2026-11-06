"""One open document: its rendered view and its raw-markdown editor."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QStackedLayout, QWidget

from .browser import MarkdownBrowser
from .editor import MarkdownEditor
from .highlighter import MarkdownHighlighter


class DocumentTab(QWidget):
    """A single document: rendered view and raw editor stacked on each other."""

    def __init__(self, file_path, title, is_dark=True):
        super().__init__()
        self.file_path = file_path
        self.title = title
        self.rendered = False
        self.mtime = None
        self.editing = False
        # Why the file could not be read on the last render, if it couldn't
        self.read_error = None
        # The markdown the view was last rendered from, for scroll syncing
        self.rendered_source = None

        self.browser = MarkdownBrowser(file_path)
        self.browser.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.browser.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.browser.verticalScrollBar().setCursor(Qt.CursorShape.PointingHandCursor)
        self.browser.horizontalScrollBar().setCursor(Qt.CursorShape.PointingHandCursor)

        self.editor = MarkdownEditor()
        self.highlighter = MarkdownHighlighter(self.editor.document(), is_dark)
        # Dirty state is tracked against the last loaded/saved text: the
        # document's own modified flag also trips on highlighting passes
        self._clean_text = self.editor.toPlainText()
        # The dirty state the tab label currently shows
        self.shown_dirty = False

        self.stack = QStackedLayout(self)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.browser)
        self.stack.addWidget(self.editor)

    def is_dirty(self):
        return self.editor.toPlainText() != self._clean_text

    def mark_clean(self):
        self._clean_text = self.editor.toPlainText()

    def revert(self):
        """Throw the edits away: back to the last loaded or saved text."""
        self.set_editor_text(self._clean_text)

    def current_view(self):
        return self.editor if self.editing else self.browser

    def set_editing(self, editing):
        self.editing = editing
        self.stack.setCurrentWidget(self.editor if editing else self.browser)

    def set_editor_text(self, text):
        if text == self._clean_text and not self.is_dirty():
            # Already showing exactly this: reloading would only re-highlight
            # the whole document and drop the cursor and undo history
            return
        # Set the baseline first: setPlainText emits textChanged while it runs,
        # and the dirty check must not see the old baseline. The document's
        # signals must stay live — the widget relies on them to lay text out.
        self._clean_text = text
        self.editor.setPlainText(text)
        self.mark_clean()
