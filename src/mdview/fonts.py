"""The bundled typeface and the system's monospace font.

Inter ships with the package rather than being looked up in the system, and
code uses a monospace family that is known to be installed: Qt's rich-text engine matches only the *first* family of a CSS
stack that exists and then falls back to the default face — it never walks the
list down to the generic `monospace` keyword. A stack naming fonts that may be
missing therefore renders code in a proportional font, silently.
"""

import os
import sys

from PyQt6.QtGui import QFontDatabase

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")

UI_FAMILY = "Inter"
# Preferred to the Windows default, Courier New
WINDOWS_MONO_FAMILY = "Consolas"

# Last resorts for a machine where no better family could be found
UI_FALLBACK = "sans-serif"
MONO_FALLBACK = "monospace"

# Menus, buttons and lists
UI_POINT_SIZE = 10
# Documents are for reading, so they start larger than the interface. Inter
# runs small for its point size; the editor's mono is set to match
DOCUMENT_POINT_SIZE = 14
EDITOR_POINT_SIZE = 15

_loaded = None


def load_fonts():
    """Register the bundled .ttf files; returns the Inter family if Qt took it."""
    global _loaded
    if _loaded is not None:
        return _loaded

    families = set()
    try:
        names = sorted(os.listdir(FONT_DIR))
    except OSError:
        names = []
    for name in names:
        if not name.lower().endswith((".ttf", ".otf")):
            continue
        font_id = QFontDatabase.addApplicationFont(os.path.join(FONT_DIR, name))
        if font_id != -1:
            families.update(QFontDatabase.applicationFontFamilies(font_id))

    _loaded = UI_FAMILY if UI_FAMILY in families else ""
    return _loaded


def ui_family():
    return load_fonts() or UI_FALLBACK


def mono_family():
    if sys.platform == "win32" and WINDOWS_MONO_FAMILY in QFontDatabase.families():
        return WINDOWS_MONO_FAMILY
    fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    return fixed.family() or MONO_FALLBACK


def ui_stack():
    """A CSS font stack for body text."""
    return _stack(ui_family(), UI_FALLBACK)


def mono_stack():
    return _stack(mono_family(), MONO_FALLBACK)


def _stack(family, generic):
    # The generic keyword is never quoted: quoting turns it into a family name
    # nothing matches
    return generic if family == generic else f"'{family}', {generic}"
