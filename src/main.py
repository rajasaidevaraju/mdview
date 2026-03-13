import sys
import os
import markdown
import subprocess
from PyQt6.QtWidgets import (QApplication, QMainWindow, QTabWidget,
                             QVBoxLayout, QTextBrowser, QLabel, QPushButton,
                             QWidget, QHBoxLayout, QToolBar, QMessageBox,
                             QComboBox)
from PyQt6.QtGui import QAction, QIcon, QColor, QPalette, QCursor
from PyQt6.QtCore import Qt, QSettings
import shutil

def is_system_dark():
    palette = QApplication.palette()
    bg = palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window)
    return bg.lightness() < 128

class MarkdownBrowser(QTextBrowser):
    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu(event.pos())
        for action in menu.actions():
            action.setIcon(QIcon())
        menu.exec(event.globalPos())

class MarkdownViewer(QMainWindow):
    def __init__(self, docs_path):
        super().__init__()
        self.docs_path = docs_path
        self.tab_file_map = {} # Maps tab index to file path
        
        # Persistence
        self.settings = QSettings("Niruthi", "MdView")
        
        # Theme management
        self.theme_mode = self.settings.value("theme_mode", "System")
        self.is_dark = self.get_effective_dark_mode()
        self.apply_theme_colors()
        
        self.icon_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logo.svg")
        self.setWindowTitle("Markdown Viewer")
        self.setWindowIcon(QIcon(self.icon_path))
        self.resize(1100, 800)

        # Main Layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        self.layout = QVBoxLayout(central_widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)

        # Toolbar
        self.toolbar = QToolBar("Main Toolbar")
        self.toolbar.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolbar)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setStyleSheet(self.get_btn_style(self.colors['accent'], self.colors['accent_hover']))
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(self.load_docs)
        self.toolbar.addWidget(self.refresh_btn)

        # Spacer
        spacer1 = QWidget()
        spacer1.setFixedWidth(10)
        self.toolbar.addWidget(spacer1)

        # Detect Editor
        self.editor_cmd = "code"
        self.editor_name = "VS Code"
        if shutil.which("gnome-text-editor"):
            self.editor_cmd = "gnome-text-editor"
            self.editor_name = "Text Editor"

        # Edit Action
        self.edit_btn = QPushButton(f"Edit in {self.editor_name}")
        # Using a secondary color for Edit button
        secondary = self.is_dark and '#e67e22' or '#f39c12'
        secondary_hover = self.is_dark and '#d35400' or '#e67e22'
        self.edit_btn.setStyleSheet(self.get_btn_style(secondary, secondary_hover))
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.clicked.connect(self.edit_current_file)
        self.toolbar.addWidget(self.edit_btn)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(False)
        self.tabs.setMovable(True)
        self.tabs.tabBar().tabMoved.connect(self.save_tab_order)
        self.tabs.currentChanged.connect(self.save_last_tab)
        self.tabs.tabBar().setCursor(Qt.CursorShape.PointingHandCursor)
        self.layout.addWidget(self.tabs)
        
        # Theme Selector in Toolbar
        spacer2 = QWidget()
        spacer2.setFixedWidth(10)
        self.toolbar.addWidget(spacer2)
        
        self.theme_combo = QComboBox()
        self.theme_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_combo.addItems(["System", "Light", "Dark"])
        self.theme_combo.setCurrentText(self.theme_mode)
        self.theme_combo.currentTextChanged.connect(self.change_theme)
        
        # Add a custom arrow indicator with dynamic color
        self.theme_layout = QHBoxLayout(self.theme_combo)
        self.theme_layout.setContentsMargins(0, 0, 10, 0)
        self.theme_layout.addStretch()
        self.arrow_label = QLabel("▼")
        self.arrow_label.setStyleSheet(f"color: {self.colors['text_main']}; font-size: 8px; border: none; background: transparent;")
        self.arrow_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.theme_layout.addWidget(self.arrow_label)
        
        self.toolbar.addWidget(self.theme_combo)
        
        self.apply_qss()
        self.fix_combo_popup()
        self.load_docs()

    def get_effective_dark_mode(self):
        if self.theme_mode == "Dark": return True
        if self.theme_mode == "Light": return False
        return is_system_dark()

    def apply_theme_colors(self):
        if self.is_dark:
            self.colors = {
                'bg_main': '#1e1e1e', 'bg_tab_pane': '#252526', 'bg_tab': '#2d2d2d',
                'bg_tab_selected': '#252526', 'text_main': '#d4d4d4', 'accent': '#007acc',
                'accent_hover': '#1e90ff', 'border': '#333333', 'toolbar_bg': '#333333',
                'toolbar_border': '#252526', 'html_bg': '#1e1e1e', 'html_text': '#d4d4d4',
                'code_bg': '#2d2d2d', 'pre_bg': '#1e1e1e', 'pre_border': '#404040',
                'blockquote_bg': '#252526', 'blockquote_border': '#007acc', 'table_row_even': '#252526'
            }
        else:
            self.colors = {
                'bg_main': '#e9ecef', 'bg_tab_pane': '#ffffff', 'bg_tab': '#dee2e6',
                'bg_tab_selected': '#ffffff', 'text_main': '#212529', 'accent': '#007aff',
                'accent_hover': '#005bb5', 'border': '#adb5bd', 'toolbar_bg': '#ffffff',
                'toolbar_border': '#adb5bd', 'html_bg': '#f8f9fa', 'html_text': '#212529',
                'code_bg': '#e9ecef', 'pre_bg': '#ffffff', 'pre_border': '#dee2e6',
                'blockquote_bg': '#f1f3f5', 'blockquote_border': '#007aff', 'table_row_even': '#eff2f5'
            }

    def fix_combo_popup(self):
        """Fix the system-themed bars in the QComboBox dropdown popup."""
        bg_color = QColor(self.colors['bg_tab_pane'])
        
        # Limit visible items to exact count to avoid empty space
        self.theme_combo.setMaxVisibleItems(self.theme_combo.count())
        
        view = self.theme_combo.view()
        view.setAutoFillBackground(True)
        
        # Set palette on the list view
        palette = view.palette()
        palette.setColor(QPalette.ColorRole.Base, bg_color)
        palette.setColor(QPalette.ColorRole.Window, bg_color)
        view.setPalette(palette)
        
        # Remove the native frame from the popup container
        popup = view.window()
        if popup:
            popup.setWindowFlags(
                Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
            )
            popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            popup.setAutoFillBackground(True)
            popup_palette = popup.palette()
            popup_palette.setColor(QPalette.ColorRole.Window, bg_color)
            popup.setPalette(popup_palette)

    def apply_qss(self):
        sb_handle = self.is_dark and '#555555' or '#bdc3c7'
        sb_hover = self.is_dark and '#777777' or '#95a5a6'
        
        self.setStyleSheet(f"""
            QToolBar {{ 
                background-color: {self.colors['toolbar_bg']}; 
                border: none;
                padding: 8px;
            }}
            QMainWindow {{ 
                background-color: {self.colors['bg_main']}; 
            }}
            
            QMainWindow::separator {{
                width: 0px;
                height: 0px;
                margin: 0px;
                padding: 0px;
            }}
            
            /* Modern ComboBox */
            QComboBox {{
                background: {self.colors['bg_tab']};
                color: {self.colors['text_main']};
                border: 1px solid {self.colors['border']};
                border-radius: 6px;
                padding: 5px 30px 5px 15px;
                min-width: 100px;
                max-width: 130px;
            }}
            QComboBox:hover {{
                border-color: {self.colors['accent']};
            }}
            QComboBox::drop-down {{
                border: none;
            }}
            QComboBox::down-arrow {{
                image: none;
            }}
            
            QComboBox QAbstractItemView {{
                background-color: {self.colors['bg_tab_pane']};
                color: {self.colors['text_main']};
                selection-background-color: {self.colors['accent']};
                selection-color: white;
                border: 1px solid {self.colors['border']};
                outline: none;
            }}
            QComboBox QAbstractItemView::item {{
                padding: 6px 15px;
                margin: 0px;
                background-color: {self.colors['bg_tab_pane']};
                color: {self.colors['text_main']};
            }}
            QComboBox QAbstractItemView::item:selected {{
                background-color: {self.colors['accent']};
                color: white;
            }}

            /* ScrollBar Styling */
            QScrollBar:vertical {{
                border: none;
                background: {self.colors['bg_main']};
                width: 12px;
                margin: 0px;
            }}
            QScrollBar::handle:vertical {{
                background: {sb_handle};
                min-height: 30px;
                border-radius: 6px;
                margin: 2px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {sb_hover};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: none;
            }}

            QScrollBar:horizontal {{
                border: none;
                background: {self.colors['bg_main']};
                height: 12px;
                margin: 0px;
            }}
            QScrollBar::handle:horizontal {{
                background: {sb_handle};
                min-width: 30px;
                border-radius: 6px;
                margin: 2px;
            }}
            QScrollBar::handle:horizontal:hover {{
                background: {sb_hover};
            }}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
                width: 0px;
            }}
            QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
                background: none;
            }}

            /* Tabs */
            QTabWidget {{
                border: none;
            }}
            QTabWidget::pane {{ 
                border: none;
                background: {self.colors['bg_tab_pane']}; 
                margin-top: 0px;
            }}
            QTabBar {{
                border: none;
            }}
            QTabBar::tab {{ 
                background: {self.colors['bg_tab']}; 
                padding: 12px 25px; 
                margin-right: 2px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                color: {self.colors['text_main']};
                border: none;
            }}
            
            /* Context Menu & Selection */
            QMenu {{
                background-color: {self.colors['bg_tab_pane']};
                border: 1px solid {self.colors['border']};
                color: {self.colors['text_main']};
            }}
            QMenu::item {{
                padding: 5px 25px 5px 10px;
            }}
            QMenu::item:selected {{
                background-color: {self.colors['accent']};
                color: white;
            }}
            QTextBrowser {{
                selection-background-color: {self.colors['accent']};
                selection-color: white;
            }}
            QTabBar::tab:selected {{ 
                background: {self.colors['bg_tab_selected']}; 
                font-weight: bold;
                border: none;
            }}
            QTabBar::tab:hover:!selected {{ 
                background: {self.is_dark and '#3d3d3d' or '#dee2e6'}; 
            }}
        """)

    def change_theme(self, mode):
        self.theme_mode = mode
        self.settings.setValue("theme_mode", mode)
        self.is_dark = self.get_effective_dark_mode()
        self.apply_theme_colors()
        self.apply_qss()
        self.fix_combo_popup()
        # Update arrow color
        self.arrow_label.setStyleSheet(f"color: {self.colors['text_main']}; font-size: 8px; border: none; background: transparent;")
        # Refresh all open tabs to apply theme
        self.load_docs()

    def save_tab_order(self):
        order = []
        for i in range(self.tabs.count()):
            order.append(self.tabs.tabText(i))
        self.settings.setValue("tab_order", order)

    def save_last_tab(self, index):
        if index >= 0:
            self.settings.setValue("last_tab", self.tabs.tabText(index))

    def get_btn_style(self, color, hover, pressed=None):
        if not pressed:
            # Shift bridge to darker for pressed state
            c = QColor(hover)
            pressed = c.darker(115).name()
            
        return f"""
            QPushButton {{
                background-color: {color};
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px 15px;
                font-weight: bold;
                font-size: 13px;
                margin-left: 5px;
            }}
            QPushButton:hover {{ 
                background-color: {hover}; 
            }}
            QPushButton:pressed {{
                background-color: {pressed};
                padding-top: 7px;
                padding-left: 16px;
            }}
        """

    def load_docs(self):
        # Remember current session's tab if this is a refresh
        current_idx = self.tabs.currentIndex()
        current_title = self.tabs.tabText(current_idx) if current_idx >= 0 else None
        
        # Block signals so we don't overwrite the 'last_tab' setting while rebuilding
        self.tabs.blockSignals(True)
        self.tabs.clear()
        self.tab_file_map.clear()
        
        if not os.path.exists(self.docs_path):
            label = QLabel(f"Docs folder not found: {self.docs_path}")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabs.addTab(label, "Error")
            self.tabs.blockSignals(False)
            return

        files = sorted([f for f in os.listdir(self.docs_path) if f.endswith(".md")])
        
        # Sort based on saved order
        saved_order = self.settings.value("tab_order", [])
        if saved_order:
            def sort_key(f):
                try: return saved_order.index(f)
                except ValueError: return 999
            files.sort(key=sort_key)

        if not files:
            label = QLabel("No .md files found in docs folder.")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabs.addTab(label, "Info")
            self.tabs.blockSignals(False)
            return

        for filename in files:
            file_path = os.path.join(self.docs_path, filename)
            # Remove .md extension for display
            display_title = filename[:-3] if filename.lower().endswith(".md") else filename
            idx = self.add_tab(display_title, file_path)
            self.tab_file_map[idx] = file_path
        
        # Determine which tab to select
        # Priority: 1. Current session title (refresh) > 2. Settings last_tab (restart)
        target_tab = current_title or self.settings.value("last_tab")
        
        if target_tab:
            for i in range(self.tabs.count()):
                if self.tabs.tabText(i) == target_tab:
                    self.tabs.setCurrentIndex(i)
                    break
        
        self.tabs.blockSignals(False)

    def edit_current_file(self):
        current_idx = self.tabs.currentIndex()
        file_path = self.tab_file_map.get(current_idx)
        
        if not file_path:
            QMessageBox.warning(self, "Error", "No file associated with this tab.")
            return

        try:
            # Construct command with flags to force focus/new window
            cmd = [self.editor_cmd]
            if self.editor_cmd == "gnome-text-editor":
                cmd.append("--new-window")
            elif self.editor_cmd == "code":
                cmd.append("-n")
            
            cmd.append(file_path)
            
            # Launch detected editor
            subprocess.Popen(cmd)
        except FileNotFoundError:
            QMessageBox.critical(self, "Error", f"Editor '{self.editor_cmd}' not found. Please ensure it's in your PATH.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to launch VS Code: {e}")

    def add_tab(self, title, file_path):
        # Read content
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                md_content = f.read()
        except Exception as e:
            md_content = f"# Error\nCould not read file: {e}"

        # Convert to HTML
        try:
            md = markdown.Markdown(extensions=[
                'fenced_code',
                'codehilite',
                'tables',
                'toc',
                'extra',
                'nl2br'
            ])
            html_content = md.convert(md_content)
        except Exception as e:
            html_content = f"<h1>Error rendering markdown</h1><p>{e}</p><pre>{md_content}</pre>"
        
        # Syntax Highlight Colors
        kw = self.is_dark and '#569cd6' or '#0033bb'
        st = self.is_dark and '#ce9178' or '#003366'
        nm = self.is_dark and '#b5cea8' or '#c03131'
        op = self.is_dark and '#d4d4d4' or '#333333'
        fn = self.is_dark and '#dcdcaa' or '#006699'

        # Premium CSS for the content
        html_style = f"""
        <style>
            body {{ 
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
                color: {self.colors['html_text']}; 
                line-height: 1.7; 
                padding: 40px; 
                max-width: 900px;
                margin: 0 auto;
                background-color: {self.colors['html_bg']};
            }}
            p, li, strong, b, ul, ol, span {{
                color: {self.colors['html_text']};
            }}
            pre {{ 
                background: {self.colors['pre_bg']}; 
                padding: 20px; 
                border-radius: 8px; 
                overflow-x: auto; 
                border: 1px solid {self.colors['pre_border']};
                font-family: 'Fira Code', 'Consolas', monospace;
            }}
            code {{ 
                background: {self.colors['code_bg']}; 
                padding: 3px 6px; 
                border-radius: 4px; 
                font-family: 'Consolas', monospace;
                color: {self.is_dark and '#4ec9b0' or '#476582'};
            }}
            h1, h2, h3, h4, h5, h6 {{ 
                color: {self.is_dark and '#ffffff' or '#1a252f'}; 
                margin-top: 1.8em; 
                margin-bottom: 0.8em;
                font-weight: 700;
            }}
            h1 {{ font-size: 2.5em; border-bottom: 3px solid {self.colors['accent']}; padding-bottom: 15px; }}
            h2 {{ font-size: 1.8em; border-bottom: 1px solid {self.is_dark and '#333' or '#e2e8f0'}; padding-bottom: 8px; }}
            
            /* Tables */
            table {{ 
                border-collapse: collapse; 
                width: 100%; 
                margin: 30px 0; 
                border: 2px solid {self.is_dark and '#444' or '#ced4da'};
                border-radius: 12px;
                background-color: {self.colors['html_bg']};
            }}
            th, td {{ 
                padding: 12px 15px; 
                text-align: left; 
                color: {self.colors['html_text']};
                border: 1px solid {self.is_dark and '#444' or '#ced4da'};
            }}
            th {{ 
                background-color: {self.is_dark and '#2d2d2d' or '#f1f3f5'}; 
                color: {self.is_dark and '#ffffff' or '#1a252f'}; 
                font-weight: 700; 
                text-transform: uppercase; 
                font-size: 0.85em; 
            }}
            tr:nth-child(even) {{ background-color: {self.colors['table_row_even']}; }}
            a {{ color: {self.colors['accent']}; text-decoration: none; font-weight: 500; }}
            a:hover {{ text-decoration: underline; color: {self.colors['accent_hover']}; }}
            blockquote {{ 
                border-left: 5px solid {self.colors['accent']}; 
                padding: 10px 20px; 
                background: {self.colors['blockquote_bg']}; 
                color: {self.is_dark and '#999' or '#5d6d7e'}; 
                margin: 20px 0;
                font-style: italic;
            }}
            img {{ max-width: 100%; height: auto; border-radius: 8px; margin: 20px 0; }}
            
            /* Syntax Highlighting */
            .codehilite .hll {{ background-color: #ffffcc }}
            .codehilite .c {{ color: #60a0b0; font-style: italic }}
            .codehilite .err {{ border: 1px solid #FF0000 }}
            .codehilite .k {{ color: {kw}; font-weight: bold }}
            .codehilite .o {{ color: {op} }}
            .codehilite .cm {{ color: #60a0b0; font-style: italic }}
            .codehilite .cp {{ color: #007020 }}
            .codehilite .c1 {{ color: #60a0b0; font-style: italic }}
            .codehilite .cs {{ color: #60a0b0; background-color: #fff0f0 }}
            .codehilite .gd {{ background-color: #A00000; color: #ffffff }}
            .codehilite .ge {{ font-style: italic }}
            .codehilite .gr {{ color: #FF0000 }}
            .codehilite .gh {{ color: #000080; font-weight: bold }}
            .codehilite .gi {{ background-color: #00A000; color: #ffffff }}
            .codehilite .go {{ color: #888888 }}
            .codehilite .gp {{ color: #c65d09; font-weight: bold }}
            .codehilite .gs {{ font-weight: bold }}
            .codehilite .gu {{ color: #800080; font-weight: bold }}
            .codehilite .gt {{ color: #0044DD }}
            .codehilite .kc {{ color: {kw}; font-weight: bold }}
            .codehilite .kd {{ color: {kw}; font-weight: bold }}
            .codehilite .kn {{ color: {kw}; font-weight: bold }}
            .codehilite .kp {{ color: {kw} }}
            .codehilite .kr {{ color: {kw}; font-weight: bold }}
            .codehilite .kt {{ color: #902000 }}
            .codehilite .m {{ color: {nm} }}
            .codehilite .s {{ color: {st} }}
            .codehilite .na {{ color: #4070a0 }}
            .codehilite .nb {{ color: {kw} }}
            .codehilite .nc {{ color: #0e84b5; font-weight: bold }}
            .codehilite .no {{ color: #60add5 }}
            .codehilite .nd {{ color: #555555; font-weight: bold }}
            .codehilite .ni {{ color: #d55537; font-weight: bold }}
            .codehilite .ne {{ color: #007020 }}
            .codehilite .nf {{ color: {fn} }}
            .codehilite .nl {{ color: #0020a0; font-weight: bold }}
            .codehilite .nn {{ color: #0e84b5; font-weight: bold }}
            .codehilite .nt {{ color: #062873; font-weight: bold }}
            .codehilite .nv {{ color: #bb60d5 }}
            .codehilite .ow {{ color: #007020; font-weight: bold }}
            .codehilite .w {{ color: #bbbbbb }}
            .codehilite .mf {{ color: {nm} }}
            .codehilite .mh {{ color: {nm} }}
            .codehilite .mi {{ color: {nm} }}
            .codehilite .mo {{ color: {nm} }}
            .codehilite .sb {{ color: {st} }}
            .codehilite .sc {{ color: {st} }}
            .codehilite .sd {{ color: {st}; font-style: italic }}
            .codehilite .s2 {{ color: {st} }}
            .codehilite .se {{ color: #bb6622; font-weight: bold }}
            .codehilite .sh {{ color: {st} }}
            .codehilite .si {{ color: #70a0d0; font-style: italic }}
            .codehilite .sx {{ color: #007020 }}
            .codehilite .sr {{ color: #235388 }}
            .codehilite .s1 {{ color: {st} }}
            .codehilite .ss {{ color: #517918 }}
            .codehilite .bp {{ color: #007020 }}
            .codehilite .vc {{ color: #bb60d5 }}
            .codehilite .vg {{ color: #bb60d5 }}
            .codehilite .vi {{ color: #bb60d5 }}
            .codehilite .il {{ color: {nm} }}
        </style>
        """
        
        final_html = html_style + html_content

        # Create widget
        browser = MarkdownBrowser()
        browser.setStyleSheet(f"background-color: {self.colors['html_bg']}; border: none;")
        browser.setHtml(final_html)
        browser.setOpenExternalLinks(True)
        # Smooth scrolling
        browser.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        browser.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        browser.verticalScrollBar().setCursor(Qt.CursorShape.PointingHandCursor)
        browser.horizontalScrollBar().setCursor(Qt.CursorShape.PointingHandCursor)

        return self.tabs.addTab(browser, title)

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("mdview")
    app.setDesktopFileName("mdview")
    
    # Docs path
    # Use the first argument if provided, else default to 'docs' in current dir
    if len(sys.argv) > 1:
        docs_path = sys.argv[1]
    else:
        # Default to docs relative to CWD
        docs_path = os.path.join(os.getcwd(), "docs")
    
    # Resolve absolute path
    docs_path = os.path.abspath(docs_path)
    print(f"Loading docs from: {docs_path}")
    
    viewer = MarkdownViewer(docs_path)
    viewer.show()
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
