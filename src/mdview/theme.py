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
        # Cool, faintly blue greys, stepped so each surface reads as a layer:
        # window < page < panels < chips
        return {
            'bg_main': '#16181d', 'bg_tab_pane': '#1c1f25', 'bg_tab': '#262b33',
            'bg_tab_selected': '#1c1f25', 'text_main': '#d6dbe2', 'accent': '#4c9eff',
            'accent_hover': '#7ab6ff', 'border': '#2c313a', 'toolbar_bg': '#1f232a',
            'toolbar_border': '#16181d', 'html_bg': '#1a1d23', 'html_text': '#c9d1d9',
            'code_bg': '#272c35', 'pre_bg': '#15181d', 'pre_border': '#2c313a',
            'blockquote_bg': '#1f232a', 'blockquote_border': '#4c9eff',
            'table_row_even': '#1f232a', 'table_header_bg': '#232831',
            'btn_bg': '#272c35', 'btn_hover': '#323844',
            'text_disabled': '#5c6470',
            'text_muted': '#8b949e', 'heading': '#f0f3f6', 'divider': '#2c313a',
            'code_text': '#e8b86d', 'quote_text': '#9aa4b2',
            'table_border': '#2f353f', 'table_header_text': '#aab3bf',
            'tab_hover_bg': '#232830', 'scrollbar': '#3a404b', 'scrollbar_hover': '#4d5563',
            'tooltip_bg': '#262b33', 'tooltip_border': '#3a404b',
            # Deeper than the accent, so white selected text stays legible
            'selection_bg': '#2d5a8a',
            'tab_selected_bg': '#1f2d41', 'tab_selected_text': '#7ab6ff',
        }
    else:
        # The same structure in daylight: cool neutral greys stepped from the
        # window to the page, one strong blue, amber code to match dark mode
        return {
            'bg_main': '#eef1f5', 'bg_tab_pane': '#ffffff', 'bg_tab': '#e3e8ef',
            'bg_tab_selected': '#ffffff', 'text_main': '#1f2328', 'accent': '#1f6feb',
            'accent_hover': '#1a5fd0', 'border': '#d0d7de', 'toolbar_bg': '#ffffff',
            'toolbar_border': '#d0d7de', 'html_bg': '#ffffff', 'html_text': '#1f2328',
            'code_bg': '#eff2f6', 'pre_bg': '#f6f8fa', 'pre_border': '#d0d7de',
            'blockquote_bg': '#f3f6fa', 'blockquote_border': '#1f6feb',
            'table_row_even': '#f6f8fa', 'table_header_bg': '#eef1f5',
            'btn_bg': '#eef1f5', 'btn_hover': '#e1e6ed',
            'text_disabled': '#a0a8b3',
            'text_muted': '#656d76', 'heading': '#1f2328', 'divider': '#d8dee4',
            'code_text': '#9a5b13', 'quote_text': '#57606a',
            'table_border': '#d0d7de', 'table_header_text': '#57606a',
            'tab_hover_bg': '#e3e8ef', 'scrollbar': '#c4ccd6', 'scrollbar_hover': '#a5afbc',
            'tooltip_bg': '#ffffff', 'tooltip_border': '#d0d7de',
            'selection_bg': '#1f6feb',
            'tab_selected_bg': '#dde8fb', 'tab_selected_text': '#1a5fd0',
        }

