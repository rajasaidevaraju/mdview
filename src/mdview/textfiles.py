"""Reading documents as UTF-8, rescuing the ones that aren't, and safe writes.

The viewer only opens UTF-8. A file in another encoding is refused with the
encoding it most likely is, so it can be converted in place rather than shown
as mojibake.
"""

import codecs
import os
import shutil
import tempfile

ENCODING_NAMES = {
    "utf-16": "UTF-16",
    "utf-32": "UTF-32",
    "cp1252": "Windows-1252",
    "latin-1": "Latin-1 (ISO-8859-1)",
}

# UTF-32 first: its little-endian mark begins with UTF-16's
_BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)


class NotUtf8Error(ValueError):
    """A document whose bytes are not UTF-8.

    `encoding` is the best guess at what they are, or None when there is no
    safe guess (binary data, or UTF-16 without a byte-order mark).
    """

    def __init__(self, path, raw):
        super().__init__(f"{path} is not UTF-8")
        self.path = path
        self.encoding = guess_encoding(raw)
        self.text = raw.decode(self.encoding) if self.encoding else None

    @property
    def encoding_name(self):
        return ENCODING_NAMES.get(self.encoding, self.encoding)


def read_text(path):
    """The document's text; raises NotUtf8Error for any other encoding."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        with open(path, "rb") as f:
            raw = f.read()
        raise NotUtf8Error(path, raw) from None


def guess_encoding(raw):
    for bom, name in _BOMS:
        if raw.startswith(bom):
            try:
                raw.decode(name)
            except UnicodeDecodeError:
                return None
            return name
    # NUL bytes mean UTF-16 without a mark, or not text at all
    if b"\x00" in raw:
        return None
    # Latin-1 decodes any byte at all, so it is the last resort
    for name in ("cp1252", "latin-1"):
        try:
            raw.decode(name)
        except UnicodeDecodeError:
            continue
        return name
    return None


def convert_to_utf8(path, encoding):
    """Rewrite a file as UTF-8, keeping its line endings and permissions."""
    with open(path, "rb") as f:
        text = f.read().decode(encoding)
    write_atomic(path, text)


def write_atomic(path, text):
    """Write through a temporary file, so a failed write never leaves half a file."""
    directory = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".mdview-", suffix=".tmp")
    try:
        # newline="" writes the text exactly as given
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        if os.path.exists(path):
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
