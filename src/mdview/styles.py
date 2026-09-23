"""Stylesheets: Qt widget styling and the CSS used for rendered markdown."""

from PyQt6.QtGui import QColor

from .fonts import mono_stack, ui_stack
from .theme import theme_colors


def button_style(color, hover, pressed=None):
    if not pressed:
        # Shift bridge to darker for pressed state
        c = QColor(hover)
        pressed = c.darker(115).name()

    return f"""
        QPushButton {{
            background-color: {color};
            color: white;
            border: none;
            border-radius: 6px;
            padding: 7px 16px;
            font-size: 13px;
            margin-left: 5px;
        }}
        QPushButton:hover {{
            background-color: {hover};
        }}
        QPushButton:pressed {{
            background-color: {pressed};
        }}
    """


def ghost_button_style(color, bg, hover_bg, disabled_color=None):
    """A neutral chip: grey background, with the colour in the label and icon."""
    c = QColor(color)
    pressed_bg = QColor(hover_bg).darker(112).name()
    disabled = disabled_color or f"rgba({c.red()}, {c.green()}, {c.blue()}, 0.4)"

    return f"""
        QPushButton {{
            background-color: {bg};
            color: {color};
            border: none;
            border-radius: 6px;
            padding: 7px 14px;
            font-size: 13px;
            margin-left: 5px;
        }}
        QPushButton:hover {{
            background-color: {hover_bg};
        }}
        QPushButton:pressed {{
            background-color: {pressed_bg};
        }}
        QPushButton:disabled {{
            color: {disabled};
        }}
    """


def tooltip_stylesheet(colors, is_dark):
    """Tooltips are top-level widgets, so this belongs on the application:
    a window stylesheet never reaches them and they keep the system palette.
    A tooltip floats over the document, so it gets its own shade and a hard
    edge instead of the palette's low-contrast greys."""
    return f"""
        QToolTip {{
            background-color: {colors['tooltip_bg']};
            color: {colors['text_main']};
            border: 1px solid {colors['tooltip_border']};
            border-radius: 5px;
            padding: 5px 8px;
        }}
    """


def app_stylesheet(colors, is_dark):
    """Qt style sheet for the window chrome: toolbar, tabs, menus, search bar."""
    sb_handle = colors['scrollbar']
    sb_hover = colors['scrollbar_hover']

    return f"""
        QToolBar {{
            background-color: {colors['toolbar_bg']};
            border: none;
            border-bottom: 1px solid {colors['border']};
            padding: 8px 12px;
        }}
        QMainWindow {{ 
            background-color: {colors['bg_main']}; 
        }}

        {tooltip_stylesheet(colors, is_dark)}

        QMainWindow::separator {{
            width: 0px;
            height: 0px;
            margin: 0px;
            padding: 0px;
        }}

        /* Theme picker: a chip like the toolbar buttons, with a list below */
        QComboBox {{
            background-color: {colors['btn_bg']};
            color: {colors['text_main']};
            border: none;
            border-radius: 6px;
            padding: 6px 30px 6px 10px;
            font-size: 13px;
            min-width: 92px;
            combobox-popup: 0;
        }}
        QComboBox:hover, QComboBox:on {{
            background-color: {colors['btn_hover']};
        }}
        QComboBox::drop-down {{
            border: none;
            width: 0px;
        }}
        QComboBox::down-arrow {{
            image: none;
        }}
        QComboBoxPrivateContainer {{
            background: transparent;
            border: none;
        }}
        QComboBox QAbstractItemView {{
            background-color: {colors['bg_tab_pane']};
            color: {colors['text_main']};
            border: 1px solid {colors['border']};
            border-radius: 8px;
            padding: 4px;
            outline: none;
        }}
        QComboBox QAbstractItemView::item {{
            /* Room on the right for the check beside the theme in use */
            padding: 6px 34px 6px 10px;
            border-radius: 5px;
            min-height: 18px;
        }}
        QComboBox QAbstractItemView::item:hover,
        QComboBox QAbstractItemView::item:selected {{
            background-color: {colors['btn_hover']};
            color: {colors['text_main']};
        }}

        /* ScrollBar Styling */
        QScrollBar:vertical {{
            border: none;
            background: {colors['bg_main']};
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
            background: {colors['bg_main']};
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

        /* Tabs — rounded chips, the active one filled like a toolbar button */
        QTabWidget {{
            border: none;
        }}
        QTabWidget::pane {{
            border: none;
            border-top: 1px solid {colors['border']};
            background: {colors['bg_tab_pane']};
            margin-top: 0px;
        }}
        QTabBar {{
            border: none;
        }}
        QTabBar::tab {{
            background: transparent;
            padding: 7px 16px;
            margin: 6px 2px 6px 0px;
            color: {colors['text_muted']};
            border: none;
            border-radius: 8px;
        }}
        QTabBar::tab:first {{
            margin-left: 8px;
        }}

        /* Context Menu & Selection */
        QMenu {{
            background-color: {colors['bg_tab_pane']};
            border: 1px solid {colors['border']};
            color: {colors['text_main']};
        }}
        QMenu::item {{
            padding: 5px 25px 5px 10px;
        }}
        QMenu::item:selected {{
            background-color: {colors['selection_bg']};
            color: white;
        }}
        QMenu::item:disabled {{
            color: {colors['text_disabled']};
            background-color: transparent;
        }}
        QMenu::item:disabled:selected {{
            color: {colors['text_disabled']};
            background-color: transparent;
        }}
        QMenu::separator {{
            height: 1px;
            background: {colors['border']};
            margin: 4px 8px;
        }}
        QTextBrowser {{
            selection-background-color: {colors['selection_bg']};
            selection-color: white;
        }}

        /* Search Bar */
        #searchBar {{
            background-color: {colors['toolbar_bg']};
            border-bottom: 1px solid {colors['border']};
        }}
        #searchBar QLineEdit {{
            background: {colors['bg_tab']};
            color: {colors['text_main']};
            border: 1px solid {colors['border']};
            border-radius: 4px;
            padding: 4px 10px;
        }}
        #searchBar QLineEdit:focus {{
            border-color: {colors['accent']};
        }}
        #searchBar QPushButton {{
            background: transparent;
            color: {colors['text_main']};
            border: none;
            border-radius: 4px;
            padding: 4px 8px;
        }}
        #searchBar QPushButton:hover {{
            background: {colors['bg_tab']};
        }}
        QTabBar::tab:selected {{
            background: {colors['tab_selected_bg']};
            color: {colors['tab_selected_text']};
        }}
        QTabBar::tab:hover:!selected {{
            background: {colors['tab_hover_bg']};
            color: {colors['text_main']};
        }}

        /* Archive: the status strip along the bottom and the drawer it opens */
        #archiveStrip {{
            background-color: {colors['toolbar_bg']};
            border: none;
            border-top: 1px solid {colors['border']};
        }}
        #archiveStrip:hover {{
            background-color: {colors['btn_hover']};
        }}
        #archiveStrip QLabel {{
            color: {colors['text_main']};
            font-size: 12px;
            background: transparent;
        }}
        #archiveStripHint {{
            color: {colors['text_muted']};
            font-size: 11px;
        }}
        #archiveDrawer {{
            background-color: {colors['bg_tab_pane']};
        }}
        #archiveHeader {{
            background-color: {colors['bg_tab']};
            border: none;
            border-top: 1px solid {colors['border']};
            border-bottom: 1px solid {colors['border']};
        }}
        #archiveSubtitle {{
            color: {colors['text_muted']};
            font-size: 11px;
            background: transparent;
        }}
        #archiveHeading {{
            color: {colors['text_main']};
            font-size: 13px;
            font-weight: bold;
            background: transparent;
        }}
        #archiveList {{
            background-color: {colors['bg_tab_pane']};
            color: {colors['text_main']};
            border: none;
            border-right: 1px solid {colors['border']};
            outline: none;
            padding: 4px;
        }}
        #archiveList::item {{
            padding: 7px 10px;
            border-radius: 6px;
        }}
        #archiveList::item:hover {{
            background-color: {colors['btn_bg']};
        }}
        #archiveList::item:selected {{
            background-color: {colors['accent']};
            color: white;
        }}
        #archivePreview {{
            background-color: {colors['html_bg']};
            border: none;
        }}
        #archiveDrawer QSplitter::handle {{
            background-color: {colors['border']};
        }}
    """


def code_text_color(is_dark):
    """The colour of inline code text, shared with render.style_copy_links."""
    return theme_colors(is_dark)['code_text']


def table_border_color(is_dark):
    """The tables' outline, shared with the rounded corners the browser paints."""
    return theme_colors(is_dark)['table_border']


def markdown_css(colors, is_dark):
    """CSS injected ahead of the rendered HTML of a document."""

    syn = DARK_SYNTAX if is_dark else LIGHT_SYNTAX

    # Premium CSS for the content
    html_style = f"""
    <style>
        body {{ 
            font-family: {ui_stack()};
            color: {colors['html_text']}; 
            line-height: 1.7; 
            padding: 40px; 
            max-width: 900px;
            margin: 0 auto;
            background-color: {colors['html_bg']};
        }}
        p, li, strong, b, ul, ol, span {{
            color: {colors['html_text']};
        }}
        pre {{ 
            background: {colors['pre_bg']}; 
            padding: 20px; 
            border-radius: 8px; 
            overflow-x: auto; 
            border: 1px solid {colors['pre_border']};
            font-family: {mono_stack()};
        }}
        code {{ 
            background: {colors['code_bg']}; 
            padding: 3px 6px; 
            border-radius: 4px; 
            font-family: {mono_stack()};
            color: {code_text_color(is_dark)};
        }}
        /* Code inside a block sits on the block's own background, not on
           a chip per line */
        pre code {{
            background: transparent;
            padding: 0px;
            color: {colors['html_text']};
        }}
        h1, h2, h3, h4, h5, h6 {{ 
            color: {colors['heading']}; 
            margin-top: 1.8em; 
            margin-bottom: 0.8em;
            font-weight: 700;
        }}
        h1 {{ font-size: 2.5em; border-bottom: 2px solid {colors['accent']}; padding-bottom: 15px; }}
        h2 {{ font-size: 1.8em; border-bottom: 1px solid {colors['divider']}; padding-bottom: 8px; }}

        /* Tables */
        table {{ 
            border-collapse: collapse; 
            width: 100%; 
            margin: 30px 0; 
            border: 2px solid {table_border_color(is_dark)};
            background-color: {colors['html_bg']};
        }}
        th, td {{ 
            padding: 12px 15px; 
            text-align: left; 
            color: {colors['html_text']};
            border: 1px solid {colors['table_border']};
        }}
        th {{ 
            background-color: {colors['table_header_bg']}; 
            color: {colors['table_header_text']}; 
            font-weight: 700; 
            text-transform: uppercase; 
            font-size: 0.85em; 
        }}
        /* Alternating row shading is applied to the cells themselves in
           render.shade_table_rows — Qt's rich text has no :nth-child */
        a {{ color: {colors['accent']}; text-decoration: none; font-weight: 500; }}
        a:hover {{ text-decoration: underline; color: {colors['accent_hover']}; }}
        blockquote {{ 
            border-left: 5px solid {colors['accent']}; 
            padding: 10px 20px; 
            background: {colors['blockquote_bg']}; 
            color: {colors['quote_text']}; 
            margin: 20px 0;
            font-style: italic;
        }}
        img {{ max-width: 100%; height: auto; border-radius: 8px; margin: 20px 0; }}

        /* Syntax Highlighting */
        .codehilite .hll {{ background-color: {syn['hll']} }}
        .codehilite .c {{ color: {syn['comment']}; font-style: italic }}
        .codehilite .err {{ border: 1px solid {syn['error']} }}
        .codehilite .k {{ color: {syn['keyword']}; font-weight: bold }}
        .codehilite .o {{ color: {syn['operator']} }}
        .codehilite .cm {{ color: {syn['comment']}; font-style: italic }}
        .codehilite .cp {{ color: {syn['preproc']} }}
        .codehilite .c1 {{ color: {syn['comment']}; font-style: italic }}
        .codehilite .cs {{ color: {syn['comment']}; background-color: {syn['comment_special_bg']} }}
        .codehilite .gd {{ background-color: {syn['deleted_bg']}; color: #ffffff }}
        .codehilite .ge {{ font-style: italic }}
        .codehilite .gr {{ color: {syn['error']} }}
        .codehilite .gh {{ color: {syn['heading']}; font-weight: bold }}
        .codehilite .gi {{ background-color: {syn['inserted_bg']}; color: #ffffff }}
        .codehilite .go {{ color: {syn['output']} }}
        .codehilite .gp {{ color: {syn['prompt']}; font-weight: bold }}
        .codehilite .gs {{ font-weight: bold }}
        .codehilite .gu {{ color: {syn['subheading']}; font-weight: bold }}
        .codehilite .gt {{ color: {syn['traceback']} }}
        .codehilite .kc {{ color: {syn['keyword']}; font-weight: bold }}
        .codehilite .kd {{ color: {syn['keyword']}; font-weight: bold }}
        .codehilite .kn {{ color: {syn['keyword']}; font-weight: bold }}
        .codehilite .kp {{ color: {syn['keyword']} }}
        .codehilite .kr {{ color: {syn['keyword']}; font-weight: bold }}
        .codehilite .kt {{ color: {syn['type']} }}
        .codehilite .m {{ color: {syn['number']} }}
        .codehilite .s {{ color: {syn['string']} }}
        .codehilite .na {{ color: {syn['attribute']} }}
        .codehilite .nb {{ color: {syn['builtin']} }}
        .codehilite .nc {{ color: {syn['class_']}; font-weight: bold }}
        .codehilite .no {{ color: {syn['constant']} }}
        .codehilite .nd {{ color: {syn['decorator']}; font-weight: bold }}
        .codehilite .ni {{ color: {syn['entity']}; font-weight: bold }}
        .codehilite .ne {{ color: {syn['exception']} }}
        .codehilite .nf {{ color: {syn['function']} }}
        .codehilite .nl {{ color: {syn['label']}; font-weight: bold }}
        .codehilite .nn {{ color: {syn['class_']}; font-weight: bold }}
        .codehilite .nt {{ color: {syn['tag']}; font-weight: bold }}
        .codehilite .nv {{ color: {syn['variable']} }}
        .codehilite .ow {{ color: {syn['keyword_op']}; font-weight: bold }}
        .codehilite .w {{ color: {syn['whitespace']} }}
        .codehilite .mf {{ color: {syn['number']} }}
        .codehilite .mh {{ color: {syn['number']} }}
        .codehilite .mi {{ color: {syn['number']} }}
        .codehilite .mo {{ color: {syn['number']} }}
        .codehilite .sb {{ color: {syn['string']} }}
        .codehilite .sc {{ color: {syn['string']} }}
        .codehilite .sd {{ color: {syn['string']}; font-style: italic }}
        .codehilite .s2 {{ color: {syn['string']} }}
        .codehilite .se {{ color: {syn['escape']}; font-weight: bold }}
        .codehilite .sh {{ color: {syn['string']} }}
        .codehilite .si {{ color: {syn['interpolation']}; font-style: italic }}
        .codehilite .sx {{ color: {syn['preproc']} }}
        .codehilite .sr {{ color: {syn['regex']} }}
        .codehilite .s1 {{ color: {syn['string']} }}
        .codehilite .ss {{ color: {syn['symbol']} }}
        .codehilite .bp {{ color: {syn['builtin_pseudo']} }}
        .codehilite .vc {{ color: {syn['variable']} }}
        .codehilite .vg {{ color: {syn['variable']} }}
        .codehilite .vi {{ color: {syn['variable']} }}
        .codehilite .il {{ color: {syn['number']} }}
    </style>
    """
    return html_style


# Pygments token colours: GitHub's light palette, and One Dark for dark mode.
LIGHT_SYNTAX = {
    'keyword': '#cf222e', 'string': '#0a3069', 'number': '#0550ae', 'operator': '#1f2328',
    'function': '#8250df', 'comment': '#6e7781', 'comment_special_bg': 'transparent',
    'preproc': '#cf222e', 'type': '#953800', 'attribute': '#0550ae', 'builtin': '#0550ae',
    'class_': '#953800', 'constant': '#0550ae', 'decorator': '#8250df', 'entity': '#116329',
    'exception': '#953800', 'label': '#cf222e', 'tag': '#116329', 'variable': '#953800',
    'keyword_op': '#cf222e', 'whitespace': '#d0d7de', 'escape': '#0a3069',
    'interpolation': '#0550ae', 'regex': '#116329', 'symbol': '#0550ae',
    'builtin_pseudo': '#0550ae', 'hll': '#fff8c5', 'error': '#cf222e',
    'deleted_bg': '#cf222e', 'inserted_bg': '#1a7f37', 'heading': '#0550ae',
    'subheading': '#8250df', 'traceback': '#cf222e', 'prompt': '#6e7781', 'output': '#6e7781',
}

DARK_SYNTAX = {
    'keyword': '#c678dd', 'string': '#98c379', 'number': '#d19a66', 'operator': '#abb2bf',
    'function': '#61afef', 'comment': '#7f848e', 'comment_special_bg': 'transparent',
    'preproc': '#c678dd', 'type': '#e5c07b', 'attribute': '#d19a66', 'builtin': '#56b6c2',
    'class_': '#e5c07b', 'constant': '#d19a66', 'decorator': '#61afef', 'entity': '#e06c75',
    'exception': '#e06c75', 'label': '#e06c75', 'tag': '#e06c75', 'variable': '#e06c75',
    'keyword_op': '#c678dd', 'whitespace': '#3a404b', 'escape': '#56b6c2',
    'interpolation': '#56b6c2', 'regex': '#56b6c2', 'symbol': '#56b6c2',
    'builtin_pseudo': '#e5c07b', 'hll': '#2c313a', 'error': '#e06c75',
    'deleted_bg': '#8b3a42', 'inserted_bg': '#3f6b3a', 'heading': '#61afef',
    'subheading': '#c678dd', 'traceback': '#e06c75', 'prompt': '#7f848e', 'output': '#7f848e',
}
