"""The archive: which documents are hidden from the tab bar.

The list lives in a JSON file inside the docs folder, so it travels with the
documents it describes and survives reinstalls of the app. Entries are stored
by file name — the folder is the unit the viewer works with, so a name is
enough to identify a document within it.
"""

import json
import os
from datetime import datetime

from .textfiles import write_atomic

ARCHIVE_FILENAME = ".mdview-archive.json"
VERSION = 1


class ArchiveStore:
    """Reads and writes the archive file for one docs folder."""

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

    # --- Reading ---

    def load(self):
        """Re-read the file. A missing or unreadable file means "nothing archived"."""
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
            name = os.path.basename(str(entry.get("file") or ""))
            if not name or name in seen:
                continue
            seen.add(name)
            self._entries.append({
                "file": name,
                "archived_at": str(entry.get("archived_at") or ""),
            })

    def entries(self):
        """Archived documents, most recently archived first."""
        return sorted(self._entries, key=lambda e: e["archived_at"], reverse=True)

    def names(self):
        return {entry["file"] for entry in self._entries}

    def is_archived(self, filename):
        return os.path.basename(filename) in self.names()

    def __len__(self):
        return len(self._entries)

    # --- Writing ---

    def archive(self, filename):
        name = os.path.basename(filename)
        if not name or self.is_archived(name):
            return False
        return self._commit(self._entries + [{
            "file": name,
            "archived_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }])

    def unarchive(self, filename):
        name = os.path.basename(filename)
        remaining = [e for e in self._entries if e["file"] != name]
        if len(remaining) == len(self._entries):
            return False
        return self._commit(remaining)

    def prune(self):
        """Forget documents that are no longer in the folder.

        Called when the folder is listed: without it, a file deleted outside the
        app would stay in the archive for ever and silently re-hide a document
        that later reappeared under the same name.
        """
        if not self.docs_path:
            return False
        try:
            present = {f for f in os.listdir(self.docs_path) if f.endswith(".md")}
        except OSError:
            # The folder is gone or unreadable; keep the list as it stands
            return False
        remaining = [e for e in self._entries if e["file"] in present]
        if len(remaining) == len(self._entries):
            return False
        return self._commit(remaining)

    def _commit(self, entries):
        """Write `entries` out, and adopt them only once they are on disk.

        Memory never runs ahead of the file: a failed write leaves the archive
        exactly as it was, instead of a list that reverts on the next launch.
        """
        if self.path is None:
            return False
        payload = {"version": VERSION, "archived": entries}
        try:
            os.makedirs(self.docs_path, exist_ok=True)
            write_atomic(self.path, json.dumps(payload, indent=2) + "\n")
        except OSError:
            return False
        self._entries = entries
        return True
