"""The explorer: the docs folder as a tree, down the side of the window.

Groups are real subfolders of the docs folder, so a group made here is a
folder in the Files app too, and one made there shows up here. The window
owns the documents and does every move, rename and delete; the explorer shows
them, says which one was picked, and turns a drag into a move request.
"""

import os

from PyQt6.QtCore import (QEvent, QMimeData, QPoint, QRect, QRectF, QSize, Qt, QTimer,
                          pyqtSignal)
from PyQt6.QtGui import QColor, QDrag, QFont, QFontMetrics, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QLabel,
                             QStyle, QStyledItemDelegate, QToolButton, QToolTip,
                             QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .icons import svg_icon, svg_pixmap

# What an item is, what it stands for, and the folder it sits in
KIND = Qt.ItemDataRole.UserRole
PAYLOAD = Qt.ItemDataRole.UserRole + 1
PARENT = Qt.ItemDataRole.UserRole + 2

FOLDER = "folder"
DOCUMENT = "document"

ICON_SIZE = 15
# Each row: its height, and the room left and right of its icon
ROW_HEIGHT = 28
ROW_PAD = 8
ICON_GAP = 8
ROW_RADIUS = 6
# How long a drag rests on a closed folder before it opens
AUTO_EXPAND_MS = 550
# What a drag inside the explorer carries: nothing but a marker, as the row
# itself is kept on the tree while the drag lasts
DRAG_MIME = "application/x-mdview-explorer-row"


def parent_folder(relpath):
    """The folder part of a path relative to the docs folder; "" at the top."""
    return os.path.dirname(relpath).replace(os.sep, "/")


def is_within(relpath, folder):
    """Whether `relpath` is `folder` itself or somewhere inside it."""
    return relpath == folder or relpath.startswith(folder + "/")


class RowDelegate(QStyledItemDelegate):
    """Draws each row as one rounded pill, icon and name.

    Qt's own drawing paints the selection into the indent beside a row too,
    a lighter block that bulges out of the pill; here the pill starts at the
    row's own indent and nothing is painted beside it.
    """

    def __init__(self, tree):
        super().__init__(tree)
        self.tree = tree

    def sizeHint(self, option, index):
        hint = super().sizeHint(option, index)
        return QSize(hint.width(), ROW_HEIGHT)

    def paint(self, painter, option, index):
        colors = self.tree.colors or {}
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        rect = option.rect.adjusted(0, 1, 0, -1)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill = None
        if selected:
            fill = colors.get('list_selected')
        elif hovered:
            fill = colors.get('list_hover')
        if fill:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(fill))
            painter.drawRoundedRect(QRectF(rect), ROW_RADIUS, ROW_RADIUS)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        x = rect.left() + ROW_PAD
        if isinstance(icon, QIcon):
            icon.paint(painter, QRect(x, rect.top() + (rect.height() - ICON_SIZE) // 2,
                                      ICON_SIZE, ICON_SIZE),
                       Qt.AlignmentFlag.AlignCenter,
                       QIcon.Mode.Selected if selected else QIcon.Mode.Normal)
        x += ICON_SIZE + ICON_GAP
        # The tree's size from the style sheet; the row adds only italics,
        # for a document never saved
        font = QFont(option.font)
        own = index.data(Qt.ItemDataRole.FontRole)
        font.setItalic(bool(own and own.italic()))
        painter.setFont(font)
        painter.setPen(QColor(colors.get('list_selected_text' if selected else 'text_main',
                                         '#cccccc')))
        text_rect = QRect(x, rect.top(), rect.right() - ROW_PAD - x, rect.height())
        text = QFontMetrics(font).elidedText(index.data() or "",
                                             Qt.TextElideMode.ElideRight, text_rect.width())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         text)
        painter.restore()


class ExplorerTree(QTreeWidget):
    """The tree, with drags turned into move requests instead of row moves.

    Qt's own internal move would rearrange the items itself; here the file
    system is the model, so a drop only asks the window to move the file, and
    the tree is rebuilt from the folder afterwards.
    """

    # (kind, payload, target folder): a document's tab or a folder's path
    move_requested = pyqtSignal(str, object, str)
    # (document's tab, target folder, tab it goes in front of or None for
    # the end): a document dropped between two others
    reorder_requested = pyqtSignal(object, str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("explorerTree")
        self.setHeaderHidden(True)
        # Folders draw their own chevron, as the item's icon
        self.setRootIsDecorated(False)
        self.setIndentation(16)
        self.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.setItemDelegate(RowDelegate(self))
        self.setMouseTracking(True)
        self.setUniformRowHeights(True)
        self.setExpandsOnDoubleClick(False)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDropIndicatorShown(False)
        # Qt's own auto-expand opens any row a drag rests on, documents
        # included, and reports them expanded; this one only opens folders
        self.setAutoExpandDelay(-1)
        self._open_timer = QTimer(self)
        self._open_timer.setSingleShot(True)
        self._open_timer.setInterval(AUTO_EXPAND_MS)
        self._open_timer.timeout.connect(self._open_rested_folder)
        self._rest_item = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # item -> tooltip text, asked at hover time so it is never stale
        self.tooltip_provider = None
        self.colors = None
        # The row being dragged, and where it would land: a folder's item,
        # or None with _drop_shown for the top of the docs folder. With
        # _drop_line, (left, y) of a line between documents instead.
        self._dragging = None
        self._drop_item = None
        self._drop_shown = False
        self._drop_line = None

    # --- Drag and drop ---

    def drop_target(self, pos):
        """Where a drop at `pos` would land: (item to highlight, folder,
        document row it goes in front of, line).

        Over a folder, or empty space for the top of the docs folder, it goes
        into that folder. A document dragged over another lands just above or
        below it, by which half the pointer is in: `line` is then (left, y)
        of the line to draw, `before` the row it goes in front of (None for
        the end of the folder) and the item to highlight None.
        """
        item = self.itemAt(pos)
        if item is None:
            return None, "", None, None
        if item.data(0, KIND) == FOLDER:
            return item, item.data(0, PAYLOAD), None, None
        folder = item.data(0, PARENT)
        dragging = self._dragging
        if (dragging is None or dragging.data(0, KIND) != DOCUMENT
                or item.data(0, PAYLOAD).file_path is None):
            return item.parent(), folder, None, None
        rect = self.visualItemRect(item)
        if pos.y() < rect.center().y():
            return None, folder, item, (rect.left(), rect.top())
        return None, folder, self.next_document(item), (rect.left(), rect.bottom() + 1)

    @staticmethod
    def next_document(item):
        """The document listed after `item` in its folder, or None."""
        parent = item.parent() or item.treeWidget().invisibleRootItem()
        index = parent.indexOfChild(item) + 1
        return parent.child(index) if index < parent.childCount() else None

    def can_drop(self, item, target, before=None, line=None):
        if item is None:
            return False
        kind, payload = item.data(0, KIND), item.data(0, PAYLOAD)
        if kind == FOLDER:
            # Not where it is already, nor into itself or anything inside it
            return target != item.data(0, PARENT) and not is_within(target, payload)
        if kind != DOCUMENT or payload.file_path is None:
            return False
        if target != item.data(0, PARENT):
            return True
        # Its own folder: only between rows, and only somewhere new
        return line is not None and before is not item and before is not self.next_document(item)

    def show_drop(self, shown, item=None, line=None):
        if (shown, item, line) == (self._drop_shown, self._drop_item, self._drop_line):
            return
        self._drop_shown, self._drop_item, self._drop_line = shown, item, line
        self.viewport().update()

    # Qt's own drag would carry a snapshot of the row, highlight and all, and
    # delete the row itself after a move; this one carries a small card and
    # leaves the tree to be rebuilt from the folder.
    def startDrag(self, actions):
        item = self.currentItem()
        if item is None or not item.flags() & Qt.ItemFlag.ItemIsDragEnabled:
            return
        drag = QDrag(self)
        # Not Qt's mimeData(): that serializes every role of the row, the
        # document's tab object included, which it cannot save
        mime = QMimeData()
        mime.setData(DRAG_MIME, b"")
        drag.setMimeData(mime)
        drag.setPixmap(self.drag_card(item))
        # The pointer sits in the card's transparent margin, so the card
        # trails below and right of it
        drag.setHotSpot(QPoint(0, 0))
        self._dragging = item
        try:
            drag.exec(Qt.DropAction.MoveAction, Qt.DropAction.MoveAction)
        finally:
            self._dragging = None
            self.rest_on(None)
            self.show_drop(False)

    def rest_on(self, item):
        """Start the wait to open the closed folder a drag is over, if any."""
        if item is not None and (item.data(0, KIND) != FOLDER or item.isExpanded()):
            item = None
        if item is self._rest_item:
            return
        self._rest_item = item
        if item is None:
            self._open_timer.stop()
        else:
            self._open_timer.start()

    def _open_rested_folder(self):
        item, self._rest_item = self._rest_item, None
        if item is not None and self._dragging is not None:
            item.setExpanded(True)

    def drag_card(self, item):
        """A floating chip with the dragged row's icon and name."""
        colors = self.colors or {}
        ratio = self.devicePixelRatioF()
        metrics = QFontMetrics(self.font())
        text = metrics.elidedText(item.text(0).removesuffix(" •"),
                                  Qt.TextElideMode.ElideRight, 220)
        pad_x, gap = 10, 7
        width = pad_x * 2 + ICON_SIZE + gap + metrics.horizontalAdvance(text)
        height = max(ICON_SIZE, metrics.height()) + 12
        margin_x, margin_y = 14, 10
        pixmap = QPixmap(int((width + margin_x) * ratio), int((height + margin_y) * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(margin_x, margin_y)
        background = QColor(colors.get('popup_bg', '#2b2b2b'))
        background.setAlpha(240)
        painter.setPen(QPen(QColor(colors.get('accent', '#0078d4')), 1))
        painter.setBrush(background)
        painter.drawRoundedRect(QRectF(0.5, 0.5, width - 1, height - 1), 6, 6)
        icon = item.icon(0)
        if item.data(0, KIND) == FOLDER:
            # The chevron says open or shut, which means nothing in flight
            icon = svg_icon("folder", colors.get('text_muted', '#9d9d9d'), ICON_SIZE)
        icon.paint(painter, QRect(pad_x, (height - ICON_SIZE) // 2, ICON_SIZE, ICON_SIZE))
        painter.setFont(self.font())
        painter.setPen(QColor(colors.get('text_main', '#cccccc')))
        painter.drawText(QRect(pad_x + ICON_SIZE + gap, 0, width, height),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        painter.end()
        return pixmap

    def dragEnterEvent(self, event):
        if (event.source() is not self or self._dragging is None
                or not event.mimeData().hasFormat(DRAG_MIME)):
            event.ignore()
            return
        super().dragEnterEvent(event)
        event.acceptProposedAction()

    def dragMoveEvent(self, event):
        # Qt's own handling scrolls near the edges
        super().dragMoveEvent(event)
        pos = event.position().toPoint()
        self.rest_on(self.itemAt(pos))
        item, target, before, line = self.drop_target(pos)
        if self.can_drop(self._dragging, target, before, line):
            self.show_drop(True, item, line)
            event.acceptProposedAction()
        else:
            self.show_drop(False)
            event.ignore()

    def dragLeaveEvent(self, event):
        self.rest_on(None)
        self.show_drop(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.rest_on(None)
        self.show_drop(False)
        item = self._dragging
        _, target, before, line = self.drop_target(event.position().toPoint())
        if not self.can_drop(item, target, before, line):
            event.ignore()
            return
        kind, payload = item.data(0, KIND), item.data(0, PAYLOAD)
        event.acceptProposedAction()
        # The move rebuilds the tree, so it waits until the drag has returned
        if line is not None:
            before_tab = before.data(0, PAYLOAD) if before is not None else None
            QTimer.singleShot(0, lambda: self.reorder_requested.emit(payload, target, before_tab))
        else:
            QTimer.singleShot(0, lambda: self.move_requested.emit(kind, payload, target))

    def drop_rect(self):
        """The area a drop lands in: a folder with everything shown inside it,
        or the whole list for the top of the docs folder."""
        viewport = self.viewport().rect()
        if self._drop_item is None:
            return viewport.adjusted(1, 1, -2, -2)
        top = self.visualItemRect(self._drop_item)
        last = self._drop_item
        while last.isExpanded() and last.childCount():
            last = last.child(last.childCount() - 1)
        bottom = self.visualItemRect(last).bottom()
        return QRect(1, top.top(), viewport.width() - 3, bottom - top.top())

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self._drop_shown:
            return
        accent = QColor((self.colors or {}).get('accent', '#0078d4'))
        if self._drop_line is not None:
            self.paint_drop_line(accent)
            return
        fill = QColor(accent)
        fill.setAlpha(36)
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(accent, 1))
        painter.setBrush(fill)
        painter.drawRoundedRect(QRectF(self.drop_rect()).adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        painter.end()

    def paint_drop_line(self, accent):
        """A line between two documents, with a ring at its start."""
        left, y = self._drop_line
        y = min(max(y, 2), self.viewport().height() - 3)
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(accent, 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # The ring sits under the row's icon, so the line's depth reads as
        # which folder the document lands in
        painter.drawEllipse(QRectF(left + 4, y - 3, 6, 6))
        painter.drawLine(QPoint(left + 10, y), QPoint(self.viewport().width() - 4, y))
        painter.end()

    def drawBranches(self, painter, rect, index):
        # The indent stays empty: the row's pill is all a row draws
        pass

    # --- Tooltips ---

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.ToolTip and self.tooltip_provider is not None:
            item = self.itemAt(event.pos())
            text = self.tooltip_provider(item) if item is not None else ""
            if text:
                # Tied to the row, so moving onto the next one asks again
                QToolTip.showText(event.globalPos(), text, self.viewport(),
                                  self.visualItemRect(item))
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().viewportEvent(event)


class DocExplorer(QFrame):
    """A header with the folder's name and actions, over the tree."""

    # A document was picked: its DocumentTab
    activated = pyqtSignal(object)
    # The folder (relative to the docs folder) a new document or folder goes in
    new_document_requested = pyqtSignal(str)
    new_folder_requested = pyqtSignal(str)
    # Which folders are open changed, so the window can remember it
    expansion_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("explorer")
        self.colors = None
        self.is_dark = True
        # Folders (relative paths) shown open
        self.expanded = set()
        self._folder_items = {}
        self._doc_items = {}
        self._quiet = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("explorerHeader")
        # Fixed, so hiding the buttons doesn't change its height
        header.setFixedHeight(38)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 0, 8, 0)
        header_layout.setSpacing(2)
        self.title = QLabel("Explorer")
        self.title.setObjectName("explorerTitle")
        header_layout.addWidget(self.title, 1)
        # Shown while the pointer is over the explorer, as in a code editor:
        # the rest of the time the header is just the folder's name
        self.actions = QWidget()
        actions_layout = QHBoxLayout(self.actions)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(2)
        self.new_doc_btn = self._header_button(
            "New document (Ctrl+N)",
            lambda: self.new_document_requested.emit(self.current_folder()))
        self.new_folder_btn = self._header_button(
            "New folder", lambda: self.new_folder_requested.emit(self.current_folder()))
        self.collapse_btn = self._header_button("Collapse all folders", self.collapse_all)
        for button in (self.new_doc_btn, self.new_folder_btn, self.collapse_btn):
            actions_layout.addWidget(button)
        self.actions.hide()
        header_layout.addWidget(self.actions)
        layout.addWidget(header)

        self.tree = ExplorerTree()
        self.tree.currentItemChanged.connect(self._current_changed)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.itemExpanded.connect(lambda item: self._expansion(item, True))
        self.tree.itemCollapsed.connect(lambda item: self._expansion(item, False))
        layout.addWidget(self.tree, 1)

    def _header_button(self, tooltip, slot):
        button = QToolButton()
        button.setObjectName("explorerButton")
        button.setToolTip(tooltip)
        button.setAutoRaise(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setFixedSize(QSize(26, 26))
        button.setIconSize(QSize(15, 15))
        button.clicked.connect(slot)
        return button

    def enterEvent(self, event):
        self.actions.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.actions.hide()
        super().leaveEvent(event)

    def apply_colors(self, colors, is_dark):
        self.colors = colors
        self.is_dark = is_dark
        muted = colors['text_muted']
        self.new_doc_btn.setIcon(svg_icon("file-plus", muted, 15))
        self.new_folder_btn.setIcon(svg_icon("folder-plus", muted, 15))
        self.collapse_btn.setIcon(svg_icon("chevrons-down-up", muted, 15))
        self.tree.colors = colors
        for item in self._folder_items.values():
            self._folder_icon(item)
        for item in self._doc_items.values():
            self._doc_icon(item)

    def set_folder_name(self, name):
        self.title.setText(name or "Explorer")
        self.title.setToolTip(name or "")

    # --- Contents ---

    def populate(self, folders, documents, current=None):
        """Show `folders` (relative paths, parents first) and `documents`.

        `documents` is (relative path or None, DocumentTab) in the order they
        are listed: never-saved documents, with None, go at the top.
        """
        self._quiet = True
        try:
            self.tree.clear()
            self._folder_items = {}
            self._doc_items = {}
            self.expanded &= set(folders)
            root = self.tree.invisibleRootItem()
            for rel in folders:
                parent = self._folder_items.get(parent_folder(rel), root)
                item = QTreeWidgetItem(parent, [os.path.basename(rel)])
                item.setData(0, KIND, FOLDER)
                item.setData(0, PAYLOAD, rel)
                item.setData(0, PARENT, parent_folder(rel))
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsDragEnabled
                              | Qt.ItemFlag.ItemIsDropEnabled)
                self._folder_items[rel] = item
            unsaved = 0
            for rel, tab in documents:
                if rel is None:
                    item = QTreeWidgetItem()
                    root.insertChild(unsaved, item)
                    unsaved += 1
                    folder = ""
                    flags = item.flags() & ~Qt.ItemFlag.ItemIsDragEnabled
                else:
                    folder = parent_folder(rel)
                    item = QTreeWidgetItem(self._folder_items.get(folder, root))
                    flags = item.flags() | Qt.ItemFlag.ItemIsDragEnabled
                item.setFlags(flags & ~Qt.ItemFlag.ItemIsDropEnabled)
                item.setData(0, KIND, DOCUMENT)
                item.setData(0, PAYLOAD, tab)
                item.setData(0, PARENT, folder)
                self._doc_items[id(tab)] = item
                self.refresh_tab(tab)
            for rel, item in self._folder_items.items():
                item.setExpanded(rel in self.expanded)
                self._folder_icon(item)
        finally:
            self._quiet = False
        if current is not None:
            self.select_tab(current)

    def refresh_tab(self, tab):
        """Bring a document's row up to date: its name and unsaved marker."""
        item = self._doc_items.get(id(tab))
        if item is None:
            return
        item.setText(0, tab.title + (" •" if tab.is_dirty() else ""))
        font = item.font(0)
        font.setItalic(tab.file_path is None)
        item.setFont(0, font)
        self._doc_icon(item)

    def _icon(self, name, color, selected_color):
        """An icon in `color`, and `selected_color` on the selected row."""
        ratio = self.devicePixelRatioF()
        icon = QIcon()
        icon.addPixmap(svg_pixmap(name, color, ICON_SIZE, ratio), QIcon.Mode.Normal)
        icon.addPixmap(svg_pixmap(name, selected_color, ICON_SIZE, ratio), QIcon.Mode.Selected)
        return icon

    def _folder_icon(self, item):
        if self.colors is None:
            return
        name = "chevron-down" if item.isExpanded() else "chevron-right"
        item.setIcon(0, self._icon(name, self.colors['text_muted'],
                                   self.colors['list_selected_text']))

    def _doc_icon(self, item):
        if self.colors is None:
            return
        tab = item.data(0, PAYLOAD)
        unsaved = tab.file_path is None
        item.setIcon(0, self._icon("edit" if unsaved else "file",
                                   self.colors['text_disabled'], self.colors['accent_hover']))

    # --- Selection ---

    def select_tab(self, tab):
        """Show `tab` as the current document, opening the folders above it."""
        item = self._doc_items.get(id(tab)) if tab is not None else None
        parent = item.parent() if item is not None else None
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        self._quiet = True
        try:
            if item is None:
                self.tree.setCurrentItem(None)
                self.tree.clearSelection()
            else:
                self.tree.setCurrentItem(item)
                self.tree.scrollToItem(item)
        finally:
            self._quiet = False

    def item_for_tab(self, tab):
        return self._doc_items.get(id(tab))

    def item_for_folder(self, rel):
        return self._folder_items.get(rel)

    def current_folder(self):
        """Where something new goes: the picked folder, or the picked document's."""
        item = self.tree.currentItem()
        if item is None:
            return ""
        if item.data(0, KIND) == FOLDER:
            return item.data(0, PAYLOAD)
        return item.data(0, PARENT)

    def select_folder(self, rel):
        item = self._folder_items.get(rel)
        if item is not None:
            self._quiet = True
            try:
                self.tree.setCurrentItem(item)
                self.tree.scrollToItem(item)
            finally:
                self._quiet = False

    def collapse_all(self):
        self.tree.collapseAll()

    def _current_changed(self, item, _previous):
        if self._quiet or item is None or item.data(0, KIND) != DOCUMENT:
            return
        self.activated.emit(item.data(0, PAYLOAD))

    def _clicked(self, item, _column):
        # A folder opens or closes on a single click, as in a code editor
        if item.data(0, KIND) == FOLDER:
            item.setExpanded(not item.isExpanded())

    def _expansion(self, item, expanded):
        if item.data(0, KIND) != FOLDER:
            # Only folders open; Qt would mark a document expanded all the same
            return
        self._folder_icon(item)
        if self._quiet:
            return
        rel = item.data(0, PAYLOAD)
        if expanded:
            self.expanded.add(rel)
        else:
            self.expanded.discard(rel)
        self.expansion_changed.emit()
