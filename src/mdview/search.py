"""The find-in-document bar and its search logic."""

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QColor, QIcon, QTextCharFormat, QTextCursor, QTextDocument
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit,
                             QSizePolicy, QTextEdit, QToolButton, QWidget)

from .browser import MarkdownBrowser
from .icons import svg_icon, svg_pixmap

# Highlighting every match costs one extra selection each; past this many the
# counter just says "1000+" and only the first ones are painted
MAX_MATCHES = 1000

# Longest selection that gets copied into the box on Ctrl+F
MAX_PREFILL = 200


class SearchBar(QWidget):
    """Ctrl+F bar. It searches whatever view `view_provider` hands back, so the
    same bar works on the rendered document and on the raw editor."""

    def __init__(self, view_provider, parent=None):
        super().__init__(parent)
        self.view_provider = view_provider
        self.setObjectName("searchBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        # The view whose matches are painted, so they can be cleared from it
        # when the tab changes or the bar closes
        self._painted_view = None
        self._cache_key = None
        self._matches = []
        self._current = -1
        self._colors = None
        self._is_dark = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(4)

        # The box is a frame holding icon, text and clear button side by
        # side: QLineEdit's own embedded actions don't centre small icons
        self.field = QFrame()
        self.field.setObjectName("searchField")
        self.field.setFixedHeight(30)
        self.field.setMinimumWidth(240)
        self.field.setMaximumWidth(380)
        self.field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        field_layout = QHBoxLayout(self.field)
        field_layout.setContentsMargins(8, 0, 4, 0)
        field_layout.setSpacing(6)

        self.search_icon = QLabel()
        self.search_icon.setObjectName("searchIcon")
        self.search_icon.setFixedSize(16, 16)
        field_layout.addWidget(self.search_icon, 0, Qt.AlignmentFlag.AlignVCenter)

        self.input = QLineEdit()
        self.input.setObjectName("searchInput")
        self.input.setPlaceholderText("Find in document")
        self.input.setFrame(False)
        self.input.textChanged.connect(self.on_text_changed)
        self.input.installEventFilter(self)
        field_layout.addWidget(self.input, 1, Qt.AlignmentFlag.AlignVCenter)

        self.clear_btn = self._button(None, "Clear")
        self.clear_btn.setObjectName("searchClear")
        self.clear_btn.clicked.connect(self.input.clear)
        self.clear_btn.hide()
        field_layout.addWidget(self.clear_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.field)

        self.case_btn = self._button("Aa", "Match case")
        self.case_btn.setObjectName("searchCase")
        self.case_btn.setCheckable(True)
        self.case_btn.toggled.connect(self.on_case_toggled)
        layout.addWidget(self.case_btn)

        self.count_label = QLabel()
        self.count_label.setObjectName("searchCount")
        self.count_label.setMinimumWidth(78)
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.count_label)

        self.prev_btn = self._button(None, "Previous match (Shift+Enter, Shift+F3)")
        self.prev_btn.clicked.connect(self.find_prev)
        layout.addWidget(self.prev_btn)

        self.next_btn = self._button(None, "Next match (Enter, F3)")
        self.next_btn.clicked.connect(self.find_next)
        layout.addWidget(self.next_btn)

        self.close_btn = self._button(None, "Close (Esc)")
        self.close_btn.clicked.connect(self.hide_bar)
        layout.addWidget(self.close_btn)

        layout.addStretch()
        self._update_status()
        self.hide()

    def _button(self, text, tip):
        btn = QToolButton()
        if text:
            btn.setText(text)
        btn.setToolTip(tip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setAutoRaise(True)
        # A click shouldn't pull focus out of the text box
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return btn

    def apply_colors(self, colors, is_dark):
        self._colors = colors
        self._is_dark = is_dark
        icon_color = colors['text_main']
        # Dimmed when there is no match to go to: Qt's own disabled look of
        # an icon barely differs from the normal one
        for button, name in ((self.prev_btn, "chevron-up"), (self.next_btn, "chevron-down")):
            icon = QIcon()
            for mode, color in ((QIcon.Mode.Normal, icon_color),
                                (QIcon.Mode.Disabled, colors['text_disabled'])):
                icon.addPixmap(svg_pixmap(name, color, 16, self.devicePixelRatioF()), mode)
            button.setIcon(icon)
        self.close_btn.setIcon(svg_icon("cancel", icon_color, 16))
        self.search_icon.setPixmap(
            svg_pixmap("search", colors['text_muted'], 16, self.devicePixelRatioF()))
        self.clear_btn.setIcon(svg_icon("cancel", colors['text_muted'], 14))
        # Repaint the matches in the new palette
        self._cache_key = None
        if self.isVisible():
            self.refresh()

    # --- Showing and hiding ---

    def show_bar(self):
        view = self.view_provider()
        selected = view.textCursor().selectedText() if view is not None else ""
        # Paragraph breaks come back as U+2029; a multi-line selection is not
        # something the one-line box can hold
        prefill = (selected and " " not in selected
                   and len(selected) <= MAX_PREFILL and selected.strip())
        self.show()
        if prefill and selected != self.input.text():
            # textChanged searches from the start of the selection, so the
            # first match is the selected text itself
            self.input.setText(selected)
        else:
            self.refresh()
        self.input.setFocus()
        self.input.selectAll()

    def hide_bar(self):
        if not self.isVisible():
            return
        self.hide()
        self._clear_paint()
        view = self.view_provider()
        if view is not None:
            view.setFocus()

    def eventFilter(self, obj, event):
        if obj is self.input and event.type() in (QEvent.Type.FocusIn,
                                                  QEvent.Type.FocusOut):
            # QSS has no :focus-within, so the frame mirrors the box's focus
            self._set_state(self.field, "focus",
                            event.type() == QEvent.Type.FocusIn)
        if obj is self.input and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self.find_prev()
                else:
                    self.find_next()
                return True
            if key == Qt.Key.Key_Escape:
                self.hide_bar()
                return True
        return super().eventFilter(obj, event)

    # --- Searching ---

    def _flags(self):
        if self.case_btn.isChecked():
            return QTextDocument.FindFlag.FindCaseSensitively
        return QTextDocument.FindFlag(0)

    def _collect(self, view, text):
        """Every match in the view's document, cached until the text, the
        query or the view changes."""
        doc = view.document()
        key = (id(view), id(doc), doc.revision(), text, self.case_btn.isChecked())
        if key == self._cache_key:
            return self._matches
        matches = []
        cursor = QTextCursor(doc)
        flags = self._flags()
        while len(matches) <= MAX_MATCHES:
            cursor = doc.find(text, cursor, flags)
            if cursor.isNull() or not cursor.hasSelection():
                break
            matches.append(QTextCursor(cursor))
        self._cache_key = key
        self._matches = matches
        return matches

    def on_text_changed(self, text):
        self.clear_btn.setVisible(bool(text))
        # Search from the start of the current selection so typing more
        # letters extends the current match instead of skipping past it
        self._search(anchor="start")

    def on_case_toggled(self, _checked):
        self._search(anchor="start")

    def refresh(self):
        """Re-run the search on the current view, e.g. after a tab change."""
        if self.isVisible():
            self._search(anchor="start")

    def find_next(self):
        if not self.isVisible():
            self.show_bar()
            return
        self._search(anchor="next")

    def find_prev(self):
        if not self.isVisible():
            self.show_bar()
            return
        self._search(anchor="prev")

    def _search(self, anchor):
        text = self.input.text()
        view = self.view_provider()
        if view is not self._painted_view:
            self._clear_paint()
        pending = isinstance(view, MarkdownBrowser) and view.loading
        if not text or view is None or pending:
            self._matches, self._current, self._cache_key = [], -1, None
            self._clear_paint()
            self._update_status(loading=pending)
            return

        matches = self._collect(view, text)
        if not matches:
            self._current = -1
        else:
            cursor = view.textCursor()
            starts = [m.selectionStart() for m in matches]
            if anchor == "start":
                pos = cursor.selectionStart()
                index = next((i for i, s in enumerate(starts) if s >= pos), 0)
            elif anchor == "next":
                pos = cursor.selectionStart()
                index = next((i for i, s in enumerate(starts) if s > pos), 0)
            else:
                pos = cursor.selectionStart()
                index = next((i for i in range(len(starts) - 1, -1, -1)
                              if starts[i] < pos), len(starts) - 1)
            self._current = index
            view.setTextCursor(matches[index])
            view.ensureCursorVisible()

        self._paint(view)
        self._update_status()

    # --- Feedback ---

    def _match_formats(self):
        if self._is_dark:
            other_bg, current_bg, current_fg = "#623315", "#9e6a03", "#ffffff"
        else:
            other_bg, current_bg, current_fg = "#fbd5a8", "#f2a33a", "#000000"
        other = QTextCharFormat()
        other.setBackground(QColor(other_bg))
        current = QTextCharFormat()
        current.setBackground(QColor(current_bg))
        current.setForeground(QColor(current_fg))
        return other, current

    def _paint(self, view):
        other, current = self._match_formats()
        selections = []
        for index, match in enumerate(self._matches[:MAX_MATCHES]):
            selection = QTextEdit.ExtraSelection()
            selection.cursor = match
            selection.format = current if index == self._current else other
            selections.append(selection)
        view.setExtraSelections(selections)
        self._painted_view = view

    def _clear_paint(self):
        view = self._painted_view
        self._painted_view = None
        if view is None:
            return
        try:
            view.setExtraSelections([])
        except RuntimeError:
            # The tab was closed and its view deleted
            pass

    def _update_status(self, loading=False):
        text = self.input.text()
        total = len(self._matches) if text else 0
        if not text:
            label, state = "", ""
        elif loading:
            label, state = "Searching…", ""
        elif total == 0:
            label, state = "No results", "none"
        else:
            shown = f"{MAX_MATCHES}+" if total > MAX_MATCHES else str(total)
            label, state = f"{self._current + 1} of {shown}", "found"
        self.count_label.setText(label)
        for button in (self.prev_btn, self.next_btn):
            button.setEnabled(total > 0)
            # The hand would promise a click that does nothing
            button.setCursor(Qt.CursorShape.PointingHandCursor if total > 0
                             else Qt.CursorShape.ArrowCursor)
        self._set_state(self.field, "state", state)
        self._set_state(self.count_label, "state", state)

    @staticmethod
    def _set_state(widget, name, value):
        if widget.property(name) != value:
            widget.setProperty(name, value)
            widget.style().unpolish(widget)
            widget.style().polish(widget)
