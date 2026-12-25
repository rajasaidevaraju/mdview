"""The explorer: the docs folder as a tree, down the side of the window.

Groups are real subfolders of the docs folder, so a group made here is a
folder in the Files app too, and one made there shows up here. The window
owns the documents and does every move, rename and delete; the explorer shows
them, says which one was picked, and turns a drag into a move request.
"""

import os

from PyQt6.QtCore import (QPersistentModelIndex, QElapsedTimer, QEvent, QItemSelection, QItemSelectionModel, QMimeData,
                          QModelIndex, QPoint, QRect, QRectF, QSize, Qt, QTimer, pyqtSignal)
from PyQt6.QtGui import QColor, QDrag, QFont, QFontMetrics, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (QTreeWidgetItemIterator, QLineEdit, QAbstractItemView, QApplication, QFrame, QHBoxLayout, QLabel,
                             QStyle, QStyledItemDelegate, QToolButton, QToolTip,
                             QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .icons import svg_icon, svg_pixmap

# What an item is, what it stands for, and the folder it sits in
KIND = Qt.ItemDataRole.UserRole
PAYLOAD = Qt.ItemDataRole.UserRole + 1
PARENT = Qt.ItemDataRole.UserRole + 2
# Whether a document is starred
STARRED = Qt.ItemDataRole.UserRole + 3

FOLDER = "folder"
DOCUMENT = "document"

ICON_SIZE = 15
# Each row: its height, and the room left and right of its icon
ROW_HEIGHT = 28
ROW_PAD = 8
ICON_GAP = 8
ROW_RADIUS = 7
# The star at the right of a starred document's row
STAR_SIZE = 13
# The accent mark at the left of the selected row
MARK_WIDTH, MARK_HEIGHT = 3, 14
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


def extends(event):
    """Whether Ctrl or Shift is held, which add rows to the selection."""
    return bool(event.modifiers()
                & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))


def shown_row(item):
    """`item`, or the outermost closed folder it is hidden in."""
    parent = item.parent()
    while parent is not None:
        if not parent.isExpanded():
            item = parent
        parent = parent.parent()
    return item


class RowSelection(QItemSelectionModel):
    """Any one row can be selected, but only saved documents together.

    What is done to several rows at once is done to files, so a folder or a
    never-saved document caught in a range would be highlighted for nothing.
    """

    @staticmethod
    def groups(index):
        return (index.data(KIND) == DOCUMENT
                and index.data(PAYLOAD).file_path is not None)

    def select(self, selection, command):
        if isinstance(selection, QModelIndex):
            selection = (QItemSelection(selection, selection) if selection.isValid()
                         else QItemSelection())
        flag = QItemSelectionModel.SelectionFlag
        if command & (flag.Select | flag.Toggle):
            indexes = selection.indexes()
            if not (command & flag.Clear and len(indexes) == 1):
                selection = QItemSelection()
                for index in indexes:
                    if self.groups(index):
                        selection.select(index, index)
                if not command & flag.Clear and not selection.isEmpty():
                    for index in self.selectedIndexes():
                        if not self.groups(index):
                            super().select(QItemSelection(index, index), flag.Deselect)
        super().select(selection, command)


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
        # The row a menu is open on, outlined; the selection stays where it was
        in_menu = (not selected and self.tree.menu_index is not None
                   and self.tree.menu_index == QPersistentModelIndex(index))
        if selected:
            fill = colors.get('list_selected')
        elif hovered or in_menu:
            fill = colors.get('list_hover')
        if fill:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(fill))
            painter.drawRoundedRect(QRectF(rect), ROW_RADIUS, ROW_RADIUS)
        if in_menu:
            painter.setPen(QPen(QColor(colors.get('accent', '#0078d4')), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5),
                                    ROW_RADIUS, ROW_RADIUS)
        if selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors.get('accent', '#0078d4')))
            painter.drawRoundedRect(
                QRectF(rect.left() + 1, rect.center().y() + 0.5 - MARK_HEIGHT / 2,
                       MARK_WIDTH, MARK_HEIGHT), MARK_WIDTH / 2, MARK_WIDTH / 2)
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
        right = rect.right() - ROW_PAD
        if index.data(STARRED):
            star = svg_pixmap("star-filled", colors.get('star', '#e2b93d'), STAR_SIZE,
                              self.tree.devicePixelRatioF())
            right -= STAR_SIZE
            painter.drawPixmap(right, rect.top() + (rect.height() - STAR_SIZE) // 2, star)
            right -= ICON_GAP
        text_rect = QRect(x, rect.top(), right - x, rect.height())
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
    # (documents' tabs, target folder, tab they go in front of or None for the
    # end, whether they were dropped between rows): several dragged together
    several_moved = pyqtSignal(list, str, object, bool)
    # A document's row was clicked three times in a row: its tab
    triple_clicked = pyqtSignal(object)
    # A click left no row selected
    emptied = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("explorerTree")
        self.setHeaderHidden(True)
        # Folders draw their own chevron, as the item's icon
        self.setRootIsDecorated(False)
        self.setIndentation(16)
        self.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.menu_index = None
        self.setItemDelegate(RowDelegate(self))
        self.setMouseTracking(True)
        self.setUniformRowHeights(True)
        self.setExpandsOnDoubleClick(False)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        rows = RowSelection(self.model(), self)
        self.setSelectionModel(rows)
        # Qt wires this signal up to the selection model it made itself only
        rows.currentChanged.connect(lambda current, previous: self.currentItemChanged.emit(
            self.itemFromIndex(current), self.itemFromIndex(previous)))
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
        # Every row being dragged, if there are several; _dragging is the one
        # under the pointer
        self._dragging_several = []
        self._drop_item = None
        self._drop_shown = False
        self._drop_line = None
        # The document double-clicked last, and the time since: Qt has no
        # event for a third click, only another press
        self._double_clicked = None
        self._since_double = QElapsedTimer()
        # True while a click or key that extends the selection is handled
        self.extending = False

    def selected_documents(self):
        """The documents' rows selected, top to bottom, if there are several.

        Those in a folder closed since are left out: nothing should happen to
        a document that can't be seen to be selected."""
        items = [item for item in self.selectedItems()
                 if item.data(0, KIND) == DOCUMENT and shown_row(item) is item
                 and not item.isHidden()]
        if len(items) < 2:
            return []
        return sorted(items, key=lambda item: self.visualItemRect(item).top())

    # --- Triple click ---

    def document_at(self, pos):
        item = self.itemAt(pos)
        if item is None or item.data(0, KIND) != DOCUMENT:
            return None
        return item.data(0, PAYLOAD)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            return
        self.extending = extends(event)
        super().mouseDoubleClickEvent(event)
        self.extending = False
        if event.button() == Qt.MouseButton.LeftButton and not extends(event):
            self._double_clicked = self.document_at(event.position().toPoint())
            self._since_double.start()

    def mousePressEvent(self, event):
        # A right-click only asks for the menu: the base class would make the
        # row current, which opens the document
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            return
        self.extending = extends(event)
        super().mousePressEvent(event)
        self.extending = False
        tab, self._double_clicked = self._double_clicked, None
        if (tab is not None and event.button() == Qt.MouseButton.LeftButton
                and self._since_double.elapsed() <= QApplication.doubleClickInterval()
                and self.document_at(event.position().toPoint()) is tab):
            self.triple_clicked.emit(tab)

    def keyPressEvent(self, event):
        self.extending = extends(event)
        super().keyPressEvent(event)
        self.extending = False

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            return
        self.extending = extends(event)
        super().mouseReleaseEvent(event)
        self.extending = False
        if event.button() == Qt.MouseButton.LeftButton and not self.selectedItems():
            self.emptied.emit()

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
        if self._dragging_several:
            # Onto a folder, one of them has to come from somewhere else
            return line is not None or any(
                row.data(0, PARENT) != target for row in self._dragging_several)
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
        several = self.selected_documents()
        drag = QDrag(self)
        # Not Qt's mimeData(): that serializes every role of the row, the
        # document's tab object included, which it cannot save
        mime = QMimeData()
        mime.setData(DRAG_MIME, b"")
        drag.setMimeData(mime)
        drag.setPixmap(self.drag_card(item, len(several)))
        # The pointer sits in the card's transparent margin, so the card
        # trails below and right of it
        drag.setHotSpot(QPoint(0, 0))
        self._dragging = item
        self._dragging_several = several
        try:
            drag.exec(Qt.DropAction.MoveAction, Qt.DropAction.MoveAction)
        finally:
            self._dragging = None
            self._dragging_several = []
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

    def drag_card(self, item, count=0):
        """A floating chip with the dragged row's icon and name, or how many
        documents are dragged together."""
        colors = self.colors or {}
        ratio = self.devicePixelRatioF()
        metrics = QFontMetrics(self.font())
        name = f"{count} documents" if count else item.text(0).removesuffix(" •")
        text = metrics.elidedText(name,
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
        if self._dragging_several:
            rows = self._dragging_several
            while before is not None and before in rows:
                before = self.next_document(before)
            tabs = [row.data(0, PAYLOAD) for row in rows]
            before_tab = before.data(0, PAYLOAD) if before is not None else None
            QTimer.singleShot(0, lambda: self.several_moved.emit(
                tabs, target, before_tab, line is not None))
        elif line is not None:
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
        # The document last selected, and its folder then
        self._shown = (None, None)
        self._quiet = False
        # tab -> whether it is starred, asked as its row is brought up to date
        self.is_starred = lambda tab: False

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

        # Narrows the tree to the names holding what is typed
        holder = QWidget()
        holder_layout = QHBoxLayout(holder)
        holder_layout.setContentsMargins(8, 0, 8, 8)
        self.filter = QLineEdit()
        self.filter.setObjectName("explorerFilter")
        self.filter.setPlaceholderText("Filter files and folders")
        self.filter.setClearButtonEnabled(True)
        self.search_mark = self.filter.addAction(QIcon(), QLineEdit.ActionPosition.LeadingPosition)
        self.filter.textChanged.connect(lambda _: self.apply_filter())
        self.filter.returnPressed.connect(self._open_first_match)
        self.filter.installEventFilter(self)
        holder_layout.addWidget(self.filter)
        layout.addWidget(holder)
        self.no_match = QLabel("No matching files")
        self.no_match.setObjectName("explorerNoMatch")
        self.no_match.hide()
        layout.addWidget(self.no_match)

        self.tree = ExplorerTree()
        self.tree.currentItemChanged.connect(self._current_changed)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.emptied.connect(self._select_shown)
        self.tree.itemExpanded.connect(lambda item: self._expansion(item, True))
        self.tree.itemCollapsed.connect(lambda item: self._expansion(item, False))
        layout.addWidget(self.tree, 1)

    # --- Filtering ---

    def query(self):
        return self.filter.text().strip().lower()

    def focus_filter(self):
        self.filter.setFocus()
        self.filter.selectAll()

    def apply_filter(self):
        """Show what matches, the folders leading to it, and all that is in a
        folder whose name matches. With nothing typed, the tree as it was."""
        query = self.query()

        def visit(parent, named):
            any_shown = False
            for row in range(parent.childCount()):
                item = parent.child(row)
                if item.data(0, KIND) == FOLDER:
                    rel = item.data(0, PAYLOAD)
                    inside = named or query in os.path.basename(rel).lower()
                    shown = visit(item, inside) or inside
                    item.setExpanded(shown if query else rel in self.expanded)
                else:
                    tab = item.data(0, PAYLOAD)
                    file_name = os.path.basename(tab.file_path or "")
                    shown = (named or query in tab.title.lower()
                             or query in file_name.lower())
                item.setHidden(not shown)
                if not shown:
                    item.setSelected(False)
                any_shown = any_shown or shown
            return any_shown

        # Folders opened to show a match are not remembered as open
        quiet, self._quiet = self._quiet, True
        try:
            found = visit(self.tree.invisibleRootItem(), False)
        finally:
            self._quiet = quiet
        self.no_match.setVisible(bool(query) and not found)

    def _open_first_match(self):
        if not self.query():
            return
        iterator = QTreeWidgetItemIterator(self.tree)
        while (item := iterator.value()) is not None:
            if item.data(0, KIND) == DOCUMENT and not item.isHidden():
                self.activated.emit(item.data(0, PAYLOAD))
                return
            iterator += 1

    def eventFilter(self, watched, event):
        if (watched is self.filter and event.type() == QEvent.Type.KeyPress
                and event.key() == Qt.Key.Key_Escape):
            self.filter.clear()
            self.tree.setFocus()
            return True
        return super().eventFilter(watched, event)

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
        self.search_mark.setIcon(svg_icon("search", muted, 15))
        self.tree.colors = colors
        for item in self._folder_items.values():
            self._folder_icon(item)
        for item in self._doc_items.values():
            self._doc_icon(item)

    def set_folder_name(self, name):
        # A filter belongs to the folder it was typed for
        if self.title.text() != (name or "Explorer"):
            self.filter.clear()
        self.title.setText(name or "Explorer")
        self.title.setToolTip(name or "")

    # --- Contents ---

    def populate(self, folders, documents, current=None):
        """Show `folders` (relative paths, parents first) and `documents`.

        `documents` is (relative path or None, DocumentTab) in the order they
        are listed: never-saved documents, with None, go at the top.
        """
        scroll = self.tree.verticalScrollBar().value()
        picked = [item.data(0, PAYLOAD) for item in self.tree.selectedItems()]
        last = self.tree.currentItem()
        last = last.data(0, PAYLOAD) if last is not None else None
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
                    # Never saved: listed where it was made, ahead of that
                    # folder's files, or else at the very top
                    folder = getattr(tab, "save_folder", "") or ""
                    if folder in self._folder_items:
                        item = QTreeWidgetItem(self._folder_items[folder])
                    else:
                        folder = ""
                        item = QTreeWidgetItem()
                        root.insertChild(unsaved, item)
                        unsaved += 1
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
        if self.query():
            self.apply_filter()
        item = self._doc_items.get(id(current)) if current is not None else None
        if item is None:
            return
        if self._shown[0] is not current or self._shown[1] != item.data(0, PARENT):
            self.select_tab(current)
            return
        # The same document as before the refresh: leave the tree as it was,
        # with a folder closed over it still closed and the list where it was
        # scrolled to
        self._select_item(shown_row(item))
        if len(picked) > 1:
            self.select_tabs(picked, last)
        self.tree.verticalScrollBar().setValue(scroll)

    def refresh_tab(self, tab):
        """Bring a document's row up to date: its name, unsaved marker and star."""
        item = self._doc_items.get(id(tab))
        if item is None:
            return
        item.setText(0, tab.title + (" •" if tab.is_dirty() else ""))
        font = item.font(0)
        font.setItalic(tab.file_path is None)
        item.setFont(0, font)
        item.setData(0, STARRED, self.is_starred(tab))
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
        self._shown = (tab, item.data(0, PARENT)) if item is not None else (None, None)
        parent = item.parent() if item is not None else None
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        self._select_item(item)

    def _select_item(self, item):
        """Select a row without announcing it as the user's pick."""
        self._quiet = True
        try:
            if item is None:
                self.tree.setCurrentItem(None)
                self.tree.clearSelection()
            else:
                # Said outright: left to itself, Qt extends the selection when
                # Shift is held, as it is for some of the shortcuts
                self.tree.setCurrentItem(
                    item, 0, QItemSelectionModel.SelectionFlag.ClearAndSelect)
                self.tree.scrollToItem(item)
        finally:
            self._quiet = False

    def select_tabs(self, tabs, last=None):
        """Select several documents, `last` being the row the keys move from."""
        items = [self._doc_items[id(tab)] for tab in tabs if id(tab) in self._doc_items]
        if not items:
            return
        self._quiet = True
        try:
            self.tree.clearSelection()
            for item in items:
                item.setSelected(True)
            current = self._doc_items.get(id(last), items[-1])
            self.tree.setCurrentItem(current, 0, QItemSelectionModel.SelectionFlag.NoUpdate)
        finally:
            self._quiet = False

    def _select_shown(self):
        """Back to the open document's row, once nothing else is selected."""
        item = self._doc_items.get(id(self._shown[0]))
        if item is not None:
            self._select_item(shown_row(item))

    def selected_item(self):
        """The one row picked. The current row can be another one, after a
        Ctrl+click took it out of the selection."""
        items = self.tree.selectedItems()
        item = items[0] if len(items) == 1 else self.tree.currentItem()
        # Never act on a row the filter has hidden
        return None if item is None or item.isHidden() else item

    def selected_tabs(self):
        """The documents selected, top to bottom, if there are several."""
        return [item.data(0, PAYLOAD) for item in self.tree.selected_documents()]

    def item_for_tab(self, tab):
        return self._doc_items.get(id(tab))

    def item_for_folder(self, rel):
        return self._folder_items.get(rel)

    def current_folder(self):
        """Where something new goes: the picked folder, or the picked document's."""
        item = self.selected_item()
        if item is None:
            return ""
        if item.data(0, KIND) == FOLDER:
            return item.data(0, PAYLOAD)
        return item.data(0, PARENT)

    def select_folder(self, rel):
        item = self._folder_items.get(rel)
        if item is not None:
            self._select_item(item)

    def collapse_all(self):
        self.tree.collapseAll()

    def _current_changed(self, item, _previous):
        if self._quiet or item is None or item.data(0, KIND) != DOCUMENT:
            return
        if self.tree.extending or len(self.tree.selectedItems()) > 1:
            # Picking several leaves the open document open
            return
        self.activated.emit(item.data(0, PAYLOAD))

    def _clicked(self, item, _column):
        if self.tree.extending:
            return
        # A folder opens or closes on a single click, as in a code editor
        if item.data(0, KIND) == FOLDER:
            item.setExpanded(not item.isExpanded())
        else:
            # It may be the current row already, picked but not opened
            self.activated.emit(item.data(0, PAYLOAD))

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
