"""Theme resolution: system dark-mode detection and the colour palettes."""

from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QApplication


def is_system_dark():
    palette = QApplication.palette()
    bg = palette.color(QPalette.ColorGroup.Active, QPalette.ColorRole.Window)
    return bg.lightness() < 128


def effective_dark_mode(theme_mode):
    """Resolve a "System"/"Light"/"Dark" preference to a boolean."""
    if theme_mode == "Dark":
        return True
    if theme_mode == "Light":
        return False
    return is_system_dark()


def theme_colors(is_dark):
    """The palette every widget and stylesheet draws from."""
    if is_dark:
        return {
            'bg_main': '#1e1e1e', 'bg_tab_pane': '#252526', 'bg_tab': '#2d2d2d',
            'bg_tab_selected': '#252526', 'text_main': '#d4d4d4', 'accent': '#007acc',
            'accent_hover': '#1e90ff', 'border': '#333333', 'toolbar_bg': '#333333',
            'toolbar_border': '#252526', 'html_bg': '#1e1e1e', 'html_text': '#d4d4d4',
            'code_bg': '#2d2d2d', 'pre_bg': '#1e1e1e', 'pre_border': '#404040',
            'blockquote_bg': '#252526', 'blockquote_border': '#007acc', 'table_row_even': '#2a2a2c', 'table_header_bg': '#3c3f44',
                'btn_bg': '#3f3f44', 'btn_hover': '#4c4c52',
            'text_disabled': '#6b6b6b'
        }
    else:
        return {
            'bg_main': '#e9ecef', 'bg_tab_pane': '#ffffff', 'bg_tab': '#dee2e6',
            'bg_tab_selected': '#ffffff', 'text_main': '#212529', 'accent': '#007aff',
            'accent_hover': '#005bb5', 'border': '#adb5bd', 'toolbar_bg': '#ffffff',
            'toolbar_border': '#adb5bd', 'html_bg': '#f8f9fa', 'html_text': '#212529',
            'code_bg': '#e9ecef', 'pre_bg': '#ffffff', 'pre_border': '#dee2e6',
            'blockquote_bg': '#f1f3f5', 'blockquote_border': '#007aff', 'table_row_even': '#eceff3', 'table_header_bg': '#d7dee6',
                'btn_bg': '#edf0f4', 'btn_hover': '#dde3ea',
            'text_disabled': '#a0a6ad'
        }

