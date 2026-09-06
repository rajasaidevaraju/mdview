"""Stylesheets: Qt widget styling and the CSS used for rendered markdown."""

from PyQt6.QtGui import QColor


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
            font-weight: bold;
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
            font-weight: bold;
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


def app_stylesheet(colors, is_dark):
    """Qt style sheet for the window chrome: toolbar, tabs, menus, search bar."""
    sb_handle = is_dark and '#555555' or '#bdc3c7'
    sb_hover = is_dark and '#777777' or '#95a5a6'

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

        QMainWindow::separator {{
            width: 0px;
            height: 0px;
            margin: 0px;
            padding: 0px;
        }}

        /* Modern ComboBox */
        QComboBox {{
            background: {colors['bg_tab']};
            color: {colors['text_main']};
            border: 1px solid {colors['border']};
            border-radius: 6px;
            padding: 5px 30px 5px 15px;
            min-width: 100px;
            max-width: 130px;
        }}
        QComboBox:hover {{
            border-color: {colors['accent']};
        }}
        QComboBox::drop-down {{
            border: none;
        }}
        QComboBox::down-arrow {{
            image: none;
        }}

        QComboBox QAbstractItemView {{
            background-color: {colors['bg_tab_pane']};
            color: {colors['text_main']};
            selection-background-color: {colors['accent']};
            selection-color: white;
            border: 1px solid {colors['border']};
            outline: none;
        }}
        QComboBox QAbstractItemView::item {{
            padding: 6px 15px;
            margin: 0px;
            background-color: {colors['bg_tab_pane']};
            color: {colors['text_main']};
        }}
        QComboBox QAbstractItemView::item:selected {{
            background-color: {colors['accent']};
            color: white;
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

        /* Tabs — flat strip with an accent underline on the active tab */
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
            padding: 11px 18px;
            margin: 0px 4px 0px 0px;
            color: {is_dark and '#9a9a9a' or '#6c757d'};
            border: none;
            border-bottom: 3px solid transparent;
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
            background-color: {colors['accent']};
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
            selection-background-color: {colors['accent']};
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
            font-weight: bold;
        }}
        #searchBar QPushButton:hover {{
            background: {colors['bg_tab']};
        }}
        QTabBar::tab:selected {{
            background: transparent;
            color: {colors['accent']};
            font-weight: bold;
            border-bottom: 3px solid {colors['accent']};
        }}
        QTabBar::tab:hover:!selected {{
            background: transparent;
            color: {colors['text_main']};
            border-bottom: 3px solid {is_dark and '#3d3d3d' or '#ced4da'};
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
            color: {is_dark and '#9a9a9a' or '#6c757d'};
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
            color: {is_dark and '#9a9a9a' or '#6c757d'};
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


def markdown_css(colors, is_dark):
    """CSS injected ahead of the rendered HTML of a document."""

    # Syntax Highlight Colors
    kw = is_dark and '#569cd6' or '#0033bb'
    st = is_dark and '#ce9178' or '#003366'
    nm = is_dark and '#b5cea8' or '#c03131'
    op = is_dark and '#d4d4d4' or '#333333'
    fn = is_dark and '#dcdcaa' or '#006699'

    # Premium CSS for the content
    html_style = f"""
    <style>
        body {{ 
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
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
            font-family: 'Fira Code', 'Consolas', monospace;
        }}
        code {{ 
            background: {colors['code_bg']}; 
            padding: 3px 6px; 
            border-radius: 4px; 
            font-family: 'Consolas', monospace;
            color: {is_dark and '#4ec9b0' or '#476582'};
        }}
        h1, h2, h3, h4, h5, h6 {{ 
            color: {is_dark and '#ffffff' or '#1a252f'}; 
            margin-top: 1.8em; 
            margin-bottom: 0.8em;
            font-weight: 700;
        }}
        h1 {{ font-size: 2.5em; border-bottom: 3px solid {colors['accent']}; padding-bottom: 15px; }}
        h2 {{ font-size: 1.8em; border-bottom: 1px solid {is_dark and '#333' or '#e2e8f0'}; padding-bottom: 8px; }}

        /* Tables */
        table {{ 
            border-collapse: collapse; 
            width: 100%; 
            margin: 30px 0; 
            border: 2px solid {is_dark and '#444' or '#ced4da'};
            border-radius: 12px;
            background-color: {colors['html_bg']};
        }}
        th, td {{ 
            padding: 12px 15px; 
            text-align: left; 
            color: {colors['html_text']};
            border: 1px solid {is_dark and '#444' or '#ced4da'};
        }}
        th {{ 
            background-color: {colors['table_header_bg']}; 
            color: {is_dark and '#ffffff' or '#1a252f'}; 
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
            color: {is_dark and '#999' or '#5d6d7e'}; 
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
    return html_style
