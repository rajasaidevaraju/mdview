"""The find-in-document bar and its search logic."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor, QTextDocument
from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QWidget


class SearchBar(QWidget):
    """Ctrl+F bar. It searches whatever view `view_provider` hands back, so the
    same bar works on the rendered document and on the raw editor."""

    def __init__(self, view_provider, parent=None):
        super().__init__(parent)
        self.view_provider = view_provider
        self.setObjectName("searchBar")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(5)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Find in document…")
        self.input.setMaximumWidth(350)
        self.input.textChanged.connect(self.on_text_changed)
        self.input.returnPressed.connect(self.find_next)
        layout.addWidget(self.input)

        for text, slot, tip in (("▲", self.find_prev, "Previous match (Shift+F3)"),
                                ("▼", self.find_next, "Next match (F3)"),
                                ("✕", self.hide_bar, "Close (Esc)")):
            btn = QPushButton(text)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(tip)
            btn.clicked.connect(slot)
            layout.addWidget(btn)
        layout.addStretch()
        self.hide()

    def show_bar(self):
        self.show()
        self.input.setFocus()
        self.input.selectAll()

    def hide_bar(self):
        if not self.isVisible():
            return
        self.hide()
        view = self.view_provider()
        if view is not None:
            view.setFocus()

    def on_text_changed(self, text):
        view = self.view_provider()
        if view is None:
            return
        # Restart the search from the start of the current selection so
        # typing more letters extends the current match instead of skipping it
        cursor = view.textCursor()
        cursor.setPosition(cursor.selectionStart())
        view.setTextCursor(cursor)
        if text:
            self.find(backward=False)

    def find_next(self):
        self.find(backward=False)

    def find_prev(self):
        self.find(backward=True)

    def find(self, backward):
        text = self.input.text()
        view = self.view_provider()
        if not text or view is None:
            return
        flags = QTextDocument.FindFlag.FindBackward if backward else QTextDocument.FindFlag(0)
        if not view.find(text, flags):
            # Wrap around
            original = view.textCursor()
            view.moveCursor(QTextCursor.MoveOperation.End if backward
                            else QTextCursor.MoveOperation.Start)
            if not view.find(text, flags):
                view.setTextCursor(original)
