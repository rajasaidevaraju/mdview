"""Stylesheets: Qt widget styling and the CSS used for rendered markdown."""

from PyQt6.QtGui import QColor

from .floating import SHADOW
from .fonts import mono_stack, ui_stack
from .theme import theme_colors


def button_style(color, hover, pressed=None):
    if not pressed:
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


def primary_button_style(colors, is_dark):
    """Solid accent button with white text, for a dialog's main action.

    The ghost chip's accent-on-grey label is too faint in the dark theme;
    white on the accent clears WCAG AA in both themes. Same colours as the
    toolbar's New button."""
    hover = '#086bb6' if is_dark else colors['accent_hover']
    return f"""
        QPushButton {{
            background-color: {colors['accent']};
            color: #ffffff;
            border: none;
            border-radius: 6px;
            padding: 7px 16px;
            font-size: 13px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            background-color: {hover};
        }}
        QPushButton:pressed {{
            background-color: #054b86;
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
        QToolBar#mainToolbar {{
            spacing: 3px;
            /* It is the title bar too: the window controls reach the edge */
            padding: 3px 0 3px 8px;
        }}
        QPushButton[windowControl="true"] {{
            background: transparent;
            border: none;
            border-radius: 0;
        }}
        QPushButton[windowControl="true"]:hover {{
            background: {colors['btn_bg']};
        }}
        QPushButton[windowControl="true"]:pressed {{
            background: {colors['btn_hover']};
        }}
        QPushButton#windowClose:hover, QPushButton#windowClose:pressed {{
            background: #c42b1c;
        }}
        QToolBar#mainToolbar::separator {{
            background: {colors['divider']};
            width: 1px;
            margin: 7px 5px;
        }}
        QPushButton[toolbarCommand="true"] {{
            background: transparent;
            color: {colors['text_main']};
            border: 1px solid transparent;
            border-radius: 6px;
            padding: 0 9px;
            min-height: 30px;
            font-size: 13px;
        }}
        QPushButton[toolbarCommand="true"]:hover {{
            background: {colors['btn_bg']};
        }}
        QPushButton[toolbarCommand="true"]:pressed {{
            background: {colors['btn_hover']};
        }}
        QPushButton#newDocument {{
            background: {colors['accent']};
            color: white;
            font-weight: 600;
            padding: 0 12px;
        }}
        QPushButton#newDocument:hover {{
            background: {'#086bb6' if is_dark else colors['accent_hover']};
        }}
        QPushButton#newDocument:pressed {{
            background: #054b86;
        }}
        QPushButton[toolbarCommand="true"]:focus {{
            border-color: {colors['accent_hover']};
        }}
        QPushButton#newDocument:disabled, QPushButton[toolbarCommand="true"]:disabled {{
            background: transparent;
            color: {colors['text_disabled']};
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
        QComboBox#themePicker {{
            padding: 6px 22px 6px 9px;
            min-width: 0px;
        }}
        QComboBox#themePicker QAbstractItemView::item {{
            padding: 6px 9px;
        }}
        QComboBox QAbstractItemView::item:hover,
        QComboBox QAbstractItemView::item:selected {{
            background-color: {colors['btn_hover']};
            color: {colors['text_main']};
        }}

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

        /* The documents' pages; the explorer is how you move between them */
        QTabWidget {{
            border: none;
        }}
        QTabWidget::pane {{
            border: none;
            background: {colors['bg_tab_pane']};
            margin-top: 0px;
        }}

        /* The explorer: the docs folder as a tree down the left edge */
        #explorer {{
            background-color: {colors['bg_main']};
            border: none;
        }}
        #explorerHeader {{
            background: transparent;
            border: none;
        }}
        #explorerTitle {{
            color: {colors['text_main']};
            font-size: 13px;
            font-weight: 600;
            background: transparent;
        }}
        QToolButton#explorerButton {{
            border: none;
            border-radius: 6px;
            background: transparent;
            padding: 0px;
        }}
        QToolButton#explorerButton:hover {{
            background-color: {colors['btn_bg']};
        }}
        QToolButton#explorerButton:pressed {{
            background-color: {colors['btn_hover']};
        }}
        /* Rows are drawn by the tree's delegate: a rounded pill each */
        #explorerTree {{
            background-color: {colors['bg_main']};
            color: {colors['text_main']};
            border: none;
            outline: none;
            font-size: 13px;
            padding: 0px 8px 8px 8px;
            show-decoration-selected: 0;
        }}
        /* Nothing in the indent: Qt would paint the selection there too,
           a block bulging out of the row's pill */
        #explorerTree::branch,
        #explorerTree::branch:selected,
        #explorerTree::branch:hover {{
            background: transparent;
            border: none;
            image: none;
        }}
        #explorerTree::item,
        #explorerTree::item:hover,
        #explorerTree::item:selected {{
            background: transparent;
        }}
        #sidebarSplit::handle {{
            background-color: {colors['border']};
        }}

        /* A floating card of rounded rows, like the toasts */
        QMenu {{
            background-color: {colors['popup_bg']};
            border: 1px solid {colors['popup_border']};
            border-radius: 8px;
            color: {colors['text_main']};
            padding: 5px;
            font-size: 13px;
        }}
        /* Transparent room for the shadow ContextMenu paints */
        QMenu#contextMenu {{
            margin: {SHADOW}px;
        }}
        QMenu::item {{
            padding: 6px 14px 6px 10px;
            border-radius: 5px;
            min-height: 18px;
        }}
        QMenu::icon {{
            padding-left: 10px;
        }}
        QMenu::item:selected {{
            background-color: {colors['popup_hover']};
            color: {colors['text_main']};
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
            background: {colors['popup_border']};
            margin: 5px 8px;
        }}
        QTextBrowser {{
            selection-background-color: {colors['selection_bg']};
            selection-color: white;
        }}

        #searchBar {{
            background-color: {colors['toolbar_bg']};
            border-bottom: 1px solid {colors['border']};
        }}
        #searchField {{
            background: {colors['bg_tab_pane']};
            border: 1px solid {colors['border']};
            border-radius: 6px;
        }}
        #searchField[focus="true"] {{
            border: 1px solid {colors['accent']};
        }}
        #searchField[state="none"] {{
            border: 1px solid {'#f14c4c' if is_dark else '#d32f2f'};
        }}
        #searchField QLineEdit {{
            background: transparent;
            color: {colors['text_main']};
            border: none;
            padding: 0;
            selection-background-color: {colors['selection_bg']};
            selection-color: white;
        }}
        #searchIcon {{
            background: transparent;
        }}
        #searchBar QToolButton#searchClear {{
            padding: 2px;
            min-width: 16px;
            min-height: 16px;
            border-radius: 4px;
        }}
        #searchCount {{
            color: {colors['text_muted']};
            font-size: 12px;
            padding: 0 4px;
        }}
        #searchCount[state="none"] {{
            color: {'#f14c4c' if is_dark else '#d32f2f'};
        }}
        #searchBar QToolButton {{
            background: transparent;
            color: {colors['text_main']};
            border: 1px solid transparent;
            border-radius: 5px;
            padding: 4px;
            min-width: 20px;
            min-height: 20px;
        }}
        #searchBar QToolButton:hover {{
            background: {colors['btn_bg']};
        }}
        #searchBar QToolButton:pressed {{
            background: {colors['btn_hover']};
        }}
        #searchBar QToolButton:disabled {{
            background: transparent;
            color: {colors['text_disabled']};
        }}
        #searchCase {{
            font-weight: 600;
            font-size: 12px;
            padding: 4px 6px;
        }}
        #searchBar QToolButton#searchCase:checked {{
            background: {colors['selection_bg']};
            color: #ffffff;
            border: 1px solid {colors['accent']};
        }}

        /* Archive: the toolbar's archive button and the drawer it opens */
        QPushButton#archiveButton[open="true"] {{
            background: {colors['btn_bg']};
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
            background-color: {colors['list_hover']};
        }}
        #archiveList::item:selected {{
            background-color: {colors['list_selected']};
            color: {colors['list_selected_text']};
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

    html_style = f"""
    <style>
        body {{ 
            font-family: {ui_stack()};
            color: {colors['html_text']}; 
            line-height: 1.7; 
            /* Padding and the column width come from the browser's margins:
               Qt's rich text ignores them here */
            background-color: {colors['html_bg']};
        }}
        p, li, strong, b, ul, ol, span {{
            color: {colors['html_text']};
        }}
        ul > li, ol > li {{
            margin-top: 5px;
            line-height: 120%;
        }}
        ul ul {{ list-style-type: circle; }}
        ul ul ul {{ list-style-type: square; }}
        /* Numbered lists step through 1) → a) → i) as they nest, the way
           bullets step through disc → circle → square */
        ol {{ -qt-list-number-suffix: ")"; }}
        ol ol {{ list-style-type: lower-alpha; }}
        ol ol ol {{ list-style-type: lower-roman; }}
        /* Qt's rich text ignores padding, borders and rounded corners on
           blocks: the browser pads each block and paints its box, in this
           background (code_blocks.py) */
        pre {{ 
            background: {colors['pre_bg']}; 
            /* Qt's rich text can't scroll a block sideways, so long lines
               wrap inside the box instead of running past it */
            white-space: pre-wrap;
            font-family: {mono_stack()};
        }}
        code {{ 
            background: {colors['inline_code_bg']};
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
            /* No visible effect: marks every character of a fenced block,
               highlighted spans included, so click-to-copy can skip it
               (pre-wrap blocks no longer report nonBreakableLines) */
            letter-spacing: 0px;
        }}
        /* Quiet headings: the text's own hue, a step brighter, set apart by
           size and weight. The hairlines under h1 and h2 are painted by the
           browser: Qt's rich text ignores borders on blocks */
        h1, h2, h3, h4, h5, h6 {{
            color: {colors['doc_heading']};
            margin-top: 1.6em;
            margin-bottom: 0.6em;
            font-weight: 600;
        }}
        /* Room below the hairline before the text resumes: in px, because
           Qt's rich text ignores em margins */
        h1 {{ font-size: 2em; margin-top: 0.4em; margin-bottom: 28px; }}
        h2 {{ font-size: 1.5em; margin-bottom: 24px; }}
        h3 {{ font-size: 1.25em; }}
        h4 {{ font-size: 1.05em; }}
        h5, h6 {{ font-size: 1em; color: {colors['text_muted']}; }}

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


# Pygments token colours: VS Code's Light+ and Dark+ themes.
LIGHT_SYNTAX = {
    'keyword': '#0000ff', 'string': '#a31515', 'number': '#098658', 'operator': '#000000',
    'function': '#795e26', 'comment': '#008000', 'comment_special_bg': 'transparent',
    'preproc': '#af00db', 'type': '#267f99', 'attribute': '#e50000', 'builtin': '#267f99',
    'class_': '#267f99', 'constant': '#0070c1', 'decorator': '#795e26', 'entity': '#800000',
    'exception': '#267f99', 'label': '#000000', 'tag': '#800000', 'variable': '#001080',
    'keyword_op': '#0000ff', 'whitespace': '#cecece', 'escape': '#ee0000',
    'interpolation': '#0000ff', 'regex': '#811f3f', 'symbol': '#0070c1',
    'builtin_pseudo': '#0000ff', 'hll': '#fff8c5', 'error': '#cd3131',
    'deleted_bg': '#cd3131', 'inserted_bg': '#098658', 'heading': '#800000',
    'subheading': '#800000', 'traceback': '#cd3131', 'prompt': '#616161', 'output': '#616161',
}

DARK_SYNTAX = {
    'keyword': '#569cd6', 'string': '#ce9178', 'number': '#b5cea8', 'operator': '#d4d4d4',
    'function': '#dcdcaa', 'comment': '#6a9955', 'comment_special_bg': 'transparent',
    'preproc': '#c586c0', 'type': '#4ec9b0', 'attribute': '#9cdcfe', 'builtin': '#4ec9b0',
    'class_': '#4ec9b0', 'constant': '#4fc1ff', 'decorator': '#dcdcaa', 'entity': '#569cd6',
    'exception': '#4ec9b0', 'label': '#c8c8c8', 'tag': '#569cd6', 'variable': '#9cdcfe',
    'keyword_op': '#569cd6', 'whitespace': '#3c3c3c', 'escape': '#d7ba7d',
    'interpolation': '#569cd6', 'regex': '#d16969', 'symbol': '#4fc1ff',
    'builtin_pseudo': '#569cd6', 'hll': '#2a2d2e', 'error': '#f14c4c',
    'deleted_bg': '#6e2a2a', 'inserted_bg': '#2f5a2f', 'heading': '#7fb4e6',
    'subheading': '#7fb4e6', 'traceback': '#f14c4c', 'prompt': '#9d9d9d', 'output': '#9d9d9d',
}
