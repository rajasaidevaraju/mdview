"""The archive: documents put away in the docs folder's archive/ subfolder.

Archiving moves a document from the docs folder into `archive/`, and
unarchiving moves it back, so a file manager shows at a glance what is
archived. The subfolder is what decides it: a document is archived exactly
when its file is in there. Beside it, a JSON file in the docs folder records
when each one was archived, by its path relative to the docs folder
("archive/notes.md"), and the subfolder it was archived from, if any, so
unarchiving puts it back in its group. Both travel with the documents.

The archive itself is flat: two documents of the same name, from different
subfolders, can't both be archived at once.
"""

import json
import os
from datetime import datetime

from .textfiles import write_atomic

ARCHIVE_FILENAME = ".mdview-archive.json"
ARCHIVE_DIRNAME = "archive"
VERSION = 1


class ArchiveError(Exception):
    """Archiving or unarchiving failed; the message says why, for the user."""


def clean_folder(value):
    """A stored subfolder as "a/b": no leading, trailing or doubled slashes.

    Anything that would climb out of the docs folder counts as the docs folder.
    """
    parts = [p for p in str(value or "").replace("\\", "/").split("/") if p]
    if any(p in (".", "..") for p in parts):
        return ""
    return "/".join(parts)


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


class ArchiveStore:
    """Moves documents in and out of one docs folder's archive."""

    def __init__(self, docs_path):
        self.set_folder(docs_path)

    def set_folder(self, docs_path):
        """Switch to another docs folder (None: no folder chosen yet)."""
        self.docs_path = docs_path
        self._entries = []
        self.load()

    @property
    def path(self):
        if not self.docs_path:
            return None
        return os.path.join(self.docs_path, ARCHIVE_FILENAME)

    @property
    def folder(self):
        if not self.docs_path:
            return None
        return os.path.join(self.docs_path, ARCHIVE_DIRNAME)

    def file_path(self, filename):
        """Where an archived document's file lives."""
        return os.path.join(self.folder, os.path.basename(filename))

    # --- Reading ---

    def load(self):
        """Re-read the file. A missing or unreadable file means "nothing archived".

        Entries are kept by file name. An entry recorded as a bare name, as
        before archived files had a folder of their own, is remembered as
        `legacy`: `prune` moves its file into the archive folder.
        """
        self._entries = []
        if self.path is None:
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        seen = set()
        for entry in data.get("archived") or []:
            # Tolerate a hand-edited file: accept a bare name as well as a record
            if isinstance(entry, str):
                entry = {"file": entry}
            if not isinstance(entry, dict):
                continue
            stored = str(entry.get("file") or "").replace("\\", "/")
            name = os.path.basename(stored)
            if not name or name in seen:
                continue
            seen.add(name)
            self._entries.append({
                "file": name,
                "archived_at": str(entry.get("archived_at") or ""),
                "from": clean_folder(entry.get("from")),
                "legacy": "/" not in stored,
            })

    def entries(self):
        """Archived documents, most recently archived first."""
        return sorted(self._entries, key=lambda e: e["archived_at"], reverse=True)

    def names(self):
        return {entry["file"] for entry in self._entries}

    def is_archived(self, filename):
        return os.path.basename(filename) in self.names()

    def origin(self, filename):
        """The subfolder an archived document came from; "" for the docs folder."""
        name = os.path.basename(filename)
        return next((e["from"] for e in self._entries if e["file"] == name), "")

    def reserves(self, folder, filename):
        """Whether an archived document will come back as `folder`/`filename`.

        Such a name can't be taken in the meantime, or unarchiving would have
        nowhere to go.
        """
        return (self.is_archived(filename)
                and self.origin(filename) == clean_folder(folder))

    def __len__(self):
        return len(self._entries)

    # --- Writing ---

    def archive(self, relpath):
        """Move a document from the docs folder, or a subfolder of it, into the archive.

        `relpath` is the document's path relative to the docs folder.
        """
        name = os.path.basename(relpath)
        origin = clean_folder(os.path.dirname(relpath))
        if self.folder is None or not name:
            raise ArchiveError("No docs folder is open.")
        source = os.path.join(self.docs_path, origin, name)
        target = self.file_path(name)
        if os.path.lexists(target):
            raise ArchiveError(
                f"The archive already holds a “{name}”. Rename this document, "
                "or delete the archived one, first.")
        try:
            os.makedirs(self.folder, exist_ok=True)
            os.rename(source, target)
        except OSError as e:
            raise ArchiveError(f"Could not move “{name}” into\n{self.folder}\n\n{e}")
        entries = [e for e in self._entries if e["file"] != name]
        entries.append({"file": name, "archived_at": _now(), "from": origin,
                        "legacy": False})
        if not self._commit(entries):
            self._move_back(target, source)
            raise ArchiveError(f"Could not write the archive list to\n{self.path}")

    def unarchive(self, filename):
        """Move an archived document back to where it was archived from.

        Returns its path relative to the docs folder. A subfolder that has
        gone since is made again.
        """
        name = os.path.basename(filename)
        if self.folder is None or not name:
            raise ArchiveError("No docs folder is open.")
        origin = self.origin(name)
        source = self.file_path(name)
        target = os.path.join(self.docs_path, origin, name)
        relpath = f"{origin}/{name}" if origin else name
        if os.path.lexists(target):
            where = f"The folder “{origin}”" if origin else "The docs folder"
            raise ArchiveError(
                f"{where} already has a “{name}”. Rename that document "
                "first, then unarchive this one.")
        if os.path.lexists(source):
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                os.rename(source, target)
            except OSError as e:
                raise ArchiveError(f"Could not move “{name}” back into\n"
                                   f"{self.docs_path}\n\n{e}")
        remaining = [e for e in self._entries if e["file"] != name]
        if not self._commit(remaining):
            self._move_back(target, source)
            raise ArchiveError(f"Could not write the archive list to\n{self.path}")
        return relpath

    def forget(self, filename):
        """Drop a document from the list without moving anything (it was deleted)."""
        name = os.path.basename(filename)
        remaining = [e for e in self._entries if e["file"] != name]
        if len(remaining) == len(self._entries):
            return False
        return self._commit(remaining)

    @staticmethod
    def _move_back(moved_to, came_from):
        """Undo a move whose record could not be written, so the two agree."""
        try:
            os.rename(moved_to, came_from)
        except OSError:
            pass

    def out_of_step(self):
        """Whether archive/ holds other documents than the list says.

        Old-style entries don't count: their files are not in there yet.
        """
        if not self.docs_path:
            return False
        try:
            on_disk = {f for f in os.listdir(self.folder) if f.endswith(".md")}
        except FileNotFoundError:
            on_disk = set()
        except OSError:
            return False
        return on_disk != {e["file"] for e in self._entries if not e["legacy"]}

    def prune(self):
        """Bring the list in line with the archive folder.

        Called when the folder is listed. Files moved into archive/ by hand
        are added (with no date), entries whose file has gone are dropped, and
        an old-style entry whose file is still in the docs folder has the file
        moved into archive/ — that is how an archive from before the folder
        existed, or one written by an app that leaves files in place, catches up.
        """
        if not self.docs_path:
            return False
        try:
            archived = {f for f in os.listdir(self.folder) if f.endswith(".md")}
        except FileNotFoundError:
            archived = set()
        except OSError:
            # Unreadable; keep the list as it stands
            return False

        entries = []
        for entry in self._entries:
            name = entry["file"]
            if entry["legacy"] and name not in archived:
                source = os.path.join(self.docs_path, name)
                if os.path.isfile(source):
                    try:
                        os.makedirs(self.folder, exist_ok=True)
                        os.rename(source, self.file_path(name))
                        archived.add(name)
                    except OSError:
                        pass
            if name in archived:
                entries.append(dict(entry, legacy=False))
        known = {e["file"] for e in entries}
        entries += [{"file": name, "archived_at": "", "from": "", "legacy": False}
                    for name in sorted(archived - known)]
        if entries == self._entries:
            return False
        return self._commit(entries)

    def _commit(self, entries):
        """Write `entries` out, and adopt them only once they are on disk.

        Memory never runs ahead of the file: a failed write leaves the archive
        exactly as it was, instead of a list that reverts on the next launch.
        """
        if self.path is None:
            return False
        payload = {"version": VERSION, "archived": [
            {"file": f"{ARCHIVE_DIRNAME}/{e['file']}",
             "archived_at": e["archived_at"],
             **({"from": e["from"]} if e["from"] else {})} for e in entries]}
        try:
            os.makedirs(self.docs_path, exist_ok=True)
            write_atomic(self.path, json.dumps(payload, indent=2) + "\n")
        except OSError:
            return False
        self._entries = entries
        return True
