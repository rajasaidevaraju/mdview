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
        # VS Code "Dark Modern": #181818 chrome around a #1f1f1f editor,
        # #2b2b2b hairlines, #0078d4 accent, Dark+ token colours for content
        return {
            'bg_main': '#181818', 'bg_tab_pane': '#1f1f1f', 'bg_tab': '#181818',
            'bg_tab_selected': '#1f1f1f', 'text_main': '#cccccc', 'accent': '#0078d4',
            'star': '#e2b93d', 'accent_hover': '#4daafc', 'border': '#2b2b2b', 'toolbar_bg': '#181818',
            'toolbar_border': '#2b2b2b', 'html_bg': '#1f1f1f', 'html_text': '#cccccc',
            'inline_code_bg': '#2c2d30',
            'code_bg': '#2b2b2b', 'pre_bg': '#181818', 'pre_border': '#2b2b2b',
            'blockquote_bg': '#222222', 'blockquote_border': '#616161',
            'table_header_bg': '#252526',
            # A table is one raised panel: column rules, no lines between rows
            'table_body_bg': '#2b2b2b', 'table_outline': '#454545',
            'table_row_line': '#2b2b2b',
            # A quiet main button: a wash of the accent under accent text
            'tonal_bg': '#17324a', 'tonal_hover': '#1c3e5c', 'tonal_text': '#8cc8ff',
            'btn_bg': '#313131', 'btn_hover': '#3c3c3c',
            'text_disabled': '#6e6e6e',
            'text_muted': '#9d9d9d', 'heading': '#ffffff', 'divider': '#2b2b2b',
            # Dark+ blues (markup heading, constant, variable), lightened a touch
            'h1': '#7fb4e6', 'h2': '#7dd0ff', 'h3': '#b6e5fe',
            # Headings in the preview: a soft white a step above the text
            'doc_heading': '#e8e8e8',
            'code_text': '#ce9178', 'quote_text': '#9d9d9d',
            'table_border': '#3c3c3c', 'table_header_text': '#cccccc',
            'tab_hover_bg': '#2a2d2e', 'scrollbar': '#424242', 'scrollbar_hover': '#4f4f4f',
            'tooltip_bg': '#202020', 'tooltip_border': '#454545',
            # Menus and toasts float over the document, so they sit a shade
            # above it, with dimmer shortcut hints
            'popup_bg': '#2b2b2b', 'popup_border': '#3f3f3f', 'popup_hover': '#3a3a3a',
            'popup_shortcut': '#8b8b8b',
            'selection_bg': '#04395e',
            'tab_selected_bg': '#04395e', 'tab_selected_text': '#ffffff',
            # Rows in the explorer and archive list: neutral washes, so the
            # sidebar is as quiet as the toolbar; the accent marks the icon
            'list_hover': '#252526', 'list_selected': '#2f3136',
            'list_selected_text': '#ffffff',
        }
    else:
        # VS Code "Light Modern": #f8f8f8 chrome around a white editor,
        # #e5e5e5 hairlines, #005fb8 accent, Light+ token colours for content
        return {
            'bg_main': '#f8f8f8', 'bg_tab_pane': '#ffffff', 'bg_tab': '#f8f8f8',
            'bg_tab_selected': '#ffffff', 'text_main': '#3b3b3b', 'accent': '#005fb8',
            'star': '#c28a00', 'accent_hover': '#0258a8', 'border': '#e5e5e5', 'toolbar_bg': '#f8f8f8',
            'toolbar_border': '#e5e5e5', 'html_bg': '#ffffff', 'html_text': '#3b3b3b',
            'inline_code_bg': '#eff0f3',
            'code_bg': '#f0f0f0', 'pre_bg': '#f8f8f8', 'pre_border': '#e5e5e5',
            'blockquote_bg': '#f8f8f8', 'blockquote_border': '#cecece',
            'table_header_bg': '#f2f2f2',
            'table_body_bg': '#ffffff', 'table_outline': '#d0d0d0',
            'table_row_line': '#e5e5e5',
            'tonal_bg': '#dcebf8', 'tonal_hover': '#cbe1f4', 'tonal_text': '#004a8f',
            'btn_bg': '#e5e5e5', 'btn_hover': '#cccccc',
            'text_disabled': '#a0a0a0',
            'text_muted': '#616161', 'heading': '#1f1f1f', 'divider': '#e5e5e5',
            # Light+ blues: accent, constant, variable
            'h1': '#005fb8', 'h2': '#0070c1', 'h3': '#001080',
            # Headings in the preview: near-black, a step above the text
            'doc_heading': '#1f1f1f',
            'code_text': '#a31515', 'quote_text': '#616161',
            'table_border': '#e5e5e5', 'table_header_text': '#3b3b3b',
            'tab_hover_bg': '#f2f2f2', 'scrollbar': '#c1c1c1', 'scrollbar_hover': '#929292',
            'tooltip_bg': '#f8f8f8', 'tooltip_border': '#c8c8c8',
            'popup_bg': '#ffffff', 'popup_border': '#dcdcdc', 'popup_hover': '#efefef',
            'popup_shortcut': '#8a8a8a',
            # Menu/list highlight: the accent, so white selected text stays legible
            'selection_bg': '#005fb8',
            # The current tab: a pale wash of the accent, as dark mode's tab
            # is a deep one (VS Code's light list selection is plain grey)
            'tab_selected_bg': '#dcebf8', 'tab_selected_text': '#004a8f',
            'list_hover': '#ededed', 'list_selected': '#e3e4e8',
            'list_selected_text': '#1f1f1f',
        }
