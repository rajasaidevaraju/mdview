"""Reading documents as UTF-8, rescuing the ones that aren't, and safe writes.

The viewer only opens UTF-8. A file in another encoding is refused with the
encoding it most likely is, so it can be converted in place rather than shown
as mojibake.
"""

import codecs
import errno
import os
import re
import shutil
import tempfile
import time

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


# Temporary files are private to the user; a new document should get the same
# permissions any other program would give it. Read once, at import: asking
# means setting it, which other threads would see.
_UMASK = os.umask(0o077)
os.umask(_UMASK)

# What filesystems without hard links (FAT, some network shares) answer
_NO_LINKS = (errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EMLINK)

WINDOWS = os.name == "nt"
# How often, and how far apart, to try replacing a file on Windows
REPLACE_TRIES = 10
REPLACE_WAIT = 0.05

# What Windows keeps for itself in names. A colon is the worst: text saved as
# "a:b.md" goes into a hidden stream of a file called "a".
_WINDOWS_CHARACTERS = re.compile(r'[<>:"|?*\x00-\x1f]')
_WINDOWS_DEVICES = re.compile(r"(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])\s*(\..*)?", re.IGNORECASE)


def system_name_problem(name):
    """Why this system can't have a file or folder called `name`, or None."""
    if not WINDOWS:
        return None
    if _WINDOWS_CHARACTERS.search(name):
        return 'A name can\'t contain any of < > : " | ? *'
    if _WINDOWS_DEVICES.fullmatch(name):
        return "Windows keeps that name for itself. Pick another name."
    if name.endswith((".", " ")):
        return "A name can't end with a dot or a space."
    return None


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


def file_version(stat):
    if WINDOWS:
        # The last time differs there between an open file and its path, which
        # would make every document look changed since it was read
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, 0
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def disk_version(path):
    try:
        return file_version(os.stat(path))
    except FileNotFoundError:
        return None


class DocumentChangedError(Exception):
    def __init__(self, version):
        self.version = version
        super().__init__("The document changed on disk")


def read_text(path):
    return read_versioned_text(path)[0]


def read_versioned_text(path):
    """The document's text; raises NotUtf8Error for any other encoding.

    A byte-order mark is left out: shown, it would be a stray character that
    keeps a heading on the first line from being one. Line endings come back
    as "\n". `in_format_of` puts both back on saving.
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            version = file_version(os.fstat(f.fileno()))
            return f.read(), version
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


def in_format_of(path, text):
    """`text` with the line endings and byte-order mark of the file at `path`.

    The editor knows only "\n", so without this, saving a file written on
    Windows would change every one of its lines.
    """
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return text
    windows = raw.count(b"\r\n")
    if windows > raw.count(b"\n") - windows:
        text = text.replace("\n", "\r\n")
    return "\ufeff" + text if raw.startswith(codecs.BOM_UTF8) else text


def _replace(tmp, path):
    """Put the finished file `tmp` in the place of `path`."""
    tries = REPLACE_TRIES if WINDOWS else 1
    while True:
        try:
            return os.replace(tmp, path)
        except PermissionError:
            # Windows refuses while another program, often a virus scanner,
            # has the file open, which tends to be over in a moment
            tries -= 1
            if tries <= 0:
                raise
            time.sleep(REPLACE_WAIT)


def _publish_new(tmp, path):
    """Give the finished file `tmp` the name `path`, only if it is still free."""
    if WINDOWS:
        os.rename(tmp, path)  # There, it never replaces a file
        return
    try:
        os.link(tmp, path)
        os.unlink(tmp)
    except OSError as error:
        if error.errno not in _NO_LINKS:
            raise
        # Claim the name with an empty file, then put the real one over it
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        os.replace(tmp, path)


_UNCHECKED = object()


def write_atomic(path, text, *, expected_version=_UNCHECKED):
    """Publish a complete file. An expected version of None requires a new name."""
    directory = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".mdview-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            if WINDOWS:
                f.close()  # An open file can't be renamed there
            if expected_version is None:
                os.chmod(tmp, 0o666 & ~_UMASK)
                _publish_new(tmp, path)
            else:
                actual = disk_version(path)
                if expected_version is not _UNCHECKED and actual != expected_version:
                    raise DocumentChangedError(actual)
                if actual is not None:
                    if expected_version is not _UNCHECKED and not os.access(path, os.W_OK):
                        raise PermissionError(f"Cannot write to {path}")
                    shutil.copymode(path, tmp)
                else:
                    os.chmod(tmp, 0o666 & ~_UMASK)
                _replace(tmp, path)
            return disk_version(path) if WINDOWS else file_version(os.fstat(f.fileno()))
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        except PermissionError:
            # Read-only, like the file it was to replace: Windows keeps those
            os.chmod(tmp, 0o600)
            os.unlink(tmp)
