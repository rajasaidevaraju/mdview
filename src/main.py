import sys
import os
import markdown
import subprocess
from PyQt6.QtWidgets import (QApplication, QMainWindow, QTabWidget,
                             QVBoxLayout, QTextBrowser, QLabel, QPushButton,
                             QWidget, QHBoxLayout, QToolBar, QMessageBox)
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtCore import Qt

class MarkdownViewer(QMainWindow):
    def __init__(self, docs_path):
        super().__init__()
        self.docs_path = docs_path
        self.tab_file_map = {} # Maps tab index to file path
        
        self.setWindowTitle("MdView - Markdown Viewer")
        self.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.dirname(__file__)), "logo.svg")))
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
        self.toolbar.setStyleSheet("""
            QToolBar { 
                background-color: #2c3e50; 
                border-bottom: 1px solid #1a252f;
                padding: 8px;
            }
        """)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolbar)

        # Refresh Action
        self.refresh_btn = QPushButton(" ↻ Refresh ")
        self.refresh_btn.setStyleSheet(self.get_btn_style("#3498db", "#2980b9"))
        self.refresh_btn.clicked.connect(self.load_docs)
        self.toolbar.addWidget(self.refresh_btn)

        self.toolbar.addSeparator()

        # Edit Action
        self.edit_btn = QPushButton(" ✎ Edit in VS Code ")
        self.edit_btn.setStyleSheet(self.get_btn_style("#e67e22", "#d35400"))
        self.edit_btn.clicked.connect(self.edit_current_file)
        self.toolbar.addWidget(self.edit_btn)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(False)
        self.layout.addWidget(self.tabs)
        
        # Style
        self.setStyleSheet("""
            QMainWindow { background-color: #ecf0f1; }
            QTabWidget::pane { border-top: 2px solid #3498db; background: white; }
            QTabBar::tab { 
                background: #d5dbdb; 
                padding: 12px 25px; 
                margin-right: 2px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                color: #2c3e50;
                font-family: 'Segoe UI', sans-serif;
            }
            QTabBar::tab:selected { 
                background: #FFFFFF; 
                border-bottom: 3px solid #3498db;
                font-weight: bold;
            }
            QTabBar::tab:hover:!selected { background: #e5e8e8; }
        """)

        self.load_docs()

    def get_btn_style(self, color, hover):
        return f"""
            QPushButton {{
                background-color: {color};
                color: white;
                border-radius: 4px;
                padding: 6px 15px;
                font-weight: bold;
                font-size: 13px;
                margin-left: 5px;
            }}
            QPushButton:hover {{ background-color: {hover}; }}
        """

    def load_docs(self):
        # Remember current tab
        current_idx = self.tabs.currentIndex()
        current_title = self.tabs.tabText(current_idx) if current_idx >= 0 else None

        self.tabs.clear()
        self.tab_file_map.clear()
        
        if not os.path.exists(self.docs_path):
            label = QLabel(f"Docs folder not found: {self.docs_path}")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabs.addTab(label, "Error")
            return

        files = sorted([f for f in os.listdir(self.docs_path) if f.endswith(".md")])
        
        if not files:
            label = QLabel("No .md files found in docs folder.")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabs.addTab(label, "Info")
            return

        for filename in files:
            file_path = os.path.join(self.docs_path, filename)
            idx = self.add_tab(filename, file_path)
            self.tab_file_map[idx] = file_path
        
        # Try to restore current tab
        if current_title:
            for i in range(self.tabs.count()):
                if self.tabs.tabText(i) == current_title:
                    self.tabs.setCurrentIndex(i)
                    break

    def edit_current_file(self):
        current_idx = self.tabs.currentIndex()
        file_path = self.tab_file_map.get(current_idx)
        
        if not file_path:
            QMessageBox.warning(self, "Error", "No file associated with this tab.")
            return

        try:
            # Launch VS Code with the file
            subprocess.Popen(["code", file_path])
        except FileNotFoundError:
            QMessageBox.critical(self, "Error", "VS Code ('code') command not found. Please ensure it's in your PATH.")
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
            html_content = markdown.markdown(
                md_content, 
                extensions=['extra', 'codehilite', 'toc']
            )
        except Exception as e:
            html_content = f"<h1>Error rendering markdown</h1><p>{e}</p><pre>{md_content}</pre>"
        
        # Premium CSS for the content
        html_style = """
        <style>
            body { 
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
                color: #2c3e50; 
                line-height: 1.7; 
                padding: 40px; 
                max-width: 900px;
                margin: 0 auto;
                background-color: white;
            }
            pre { 
                background: #f8f9fa; 
                padding: 20px; 
                border-radius: 8px; 
                overflow-x: auto; 
                border: 1px solid #e9ecef;
                font-family: 'Fira Code', 'Consolas', monospace;
            }
            code { 
                background: #f1f3f5; 
                padding: 3px 6px; 
                border-radius: 4px; 
                font-family: 'Consolas', monospace;
                color: #e83e8c;
            }
            h1, h2, h3, h4, h5, h6 { 
                color: #1a252f; 
                margin-top: 1.8em; 
                margin-bottom: 0.8em;
                font-weight: 700;
            }
            h1 { font-size: 2.5em; border-bottom: 2px solid #3498db; padding-bottom: 15px; }
            h2 { font-size: 1.8em; border-bottom: 1px solid #eee; padding-bottom: 8px; }
            table { border-collapse: collapse; width: 100%; margin: 30px 0; border-radius: 8px; overflow: hidden; box-shadow: 0 0 20px rgba(0,0,0,0.05); }
            th, td { border: 1px solid #f1f3f5; padding: 12px 15px; text-align: left; }
            th { background-color: #3498db; color: white; font-weight: 600; text-transform: uppercase; font-size: 0.9em; }
            tr:nth-child(even) { background-color: #f8f9fa; }
            a { color: #3498db; text-decoration: none; font-weight: 500; }
            a:hover { text-decoration: underline; color: #2980b9; }
            blockquote { 
                border-left: 5px solid #3498db; 
                padding: 10px 20px; 
                background: #f8fbff; 
                color: #5d6d7e; 
                margin: 20px 0;
                font-style: italic;
            }
            img { max-width: 100%; height: auto; border-radius: 8px; margin: 20px 0; }
        </style>
        """
        
        final_html = html_style + html_content

        # Create widget
        browser = QTextBrowser()
        browser.setHtml(final_html)
        browser.setOpenExternalLinks(True)
        # Smooth scrolling
        browser.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        return self.tabs.addTab(browser, title)

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("MdView")
    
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
