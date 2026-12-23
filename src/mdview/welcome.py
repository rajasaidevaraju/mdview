"""The first-run screen: asks which folder holds the markdown documents."""

import html
import os

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from .icons import svg_icon, svg_pixmap
from .styles import ghost_button_style


class WelcomePage(QWidget):
    """Shown in place of the tabs until a docs folder has been chosen."""

    choose = pyqtSignal()

    def __init__(self, missing=None):
        super().__init__()
        # Without this Qt leaves out the background, and the window is see-through
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        # The folder remembered from last time, if it has since gone
        self.missing = missing

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(0)
        layout.addStretch(3)

        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.icon)
        layout.addSpacing(18)

        self.heading = QLabel("Choose your docs folder")
        self.heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.heading)
        layout.addSpacing(10)

        self.text = QLabel()
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text.setWordWrap(True)
        # A fixed width lets the wrapped text work out its height
        self.text.setFixedWidth(460)
        layout.addWidget(self.text, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(24)

        self.button = QPushButton(" Choose folder…")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.clicked.connect(self.choose)
        layout.addWidget(self.button, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(12)

        self.hint = QLabel("You can change it later from the toolbar's Folder button")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.hint)
        layout.addStretch(4)

    def apply_colors(self, colors, is_dark):
        muted = colors['text_muted']
        self.setStyleSheet(f"WelcomePage {{ background-color: {colors['bg_tab_pane']}; }}")
        self.icon.setPixmap(svg_pixmap("folder", colors['accent'], 56,
                                       self.devicePixelRatioF()))
        self.heading.setStyleSheet(
            f"color: {colors['heading']}; font-size: 20px; font-weight: bold;")
        body = ("MdView lists every <b>.md</b> file in a folder, and in its subfolders, "
                "down the side of the window. "
                "Pick the folder where your markdown documents live — "
                "it's remembered for next time.")
        if self.missing:
            body = (f"The folder used last time, <code>{html.escape(self.missing)}</code>, "
                    "can't be found. " + body)
        self.text.setText(body)
        self.text.setStyleSheet(f"color: {muted}; font-size: 14px;")
        # Measure after the text and its font are in: the layout sized the
        # label before either was known
        self.text.ensurePolished()
        self.text.setMinimumHeight(self.text.heightForWidth(self.text.width()))
        self.button.setIcon(svg_icon("folder", colors['accent']))
        self.button.setStyleSheet(
            ghost_button_style(colors['accent'], colors['btn_bg'], colors['btn_hover'])
            + "QPushButton { padding: 9px 20px; font-size: 14px; margin-left: 0px; }")
        self.hint.setStyleSheet(f"color: {muted}; font-size: 11px;")


class LoadingPage(QWidget):
    """The window's first frame while the documents load: the app's logo on
    the theme's background, instead of an empty, half-built tab area."""

    def __init__(self, icon_path, docs_path):
        super().__init__()
        # Without this Qt leaves out the background, and the window is see-through
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.addStretch(3)

        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.setPixmap(QIcon(icon_path).pixmap(72, 72))
        layout.addWidget(self.icon)
        layout.addSpacing(18)

        self.text = QLabel("Loading documents…")
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.text)
        layout.addSpacing(6)

        self.folder = QLabel(os.path.basename(os.path.normpath(docs_path)))
        self.folder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.folder)
        layout.addStretch(4)

    def apply_colors(self, colors, is_dark):
        self.setStyleSheet(f"LoadingPage {{ background-color: {colors['bg_tab_pane']}; }}")
        self.text.setStyleSheet(f"color: {colors['text_main']}; font-size: 15px;")
        self.folder.setStyleSheet(f"color: {colors['text_muted']}; font-size: 12px;")
