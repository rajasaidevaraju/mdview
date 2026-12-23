"""Debounced file-system watching for the docs folder."""

import os
from contextlib import contextmanager

from PyQt6.QtCore import QFileSystemWatcher, QObject, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication


class DocsWatcher(QObject):
    """Watches the docs folder, its subfolders and the open files.

    Emits `changed(dirty_files, dir_changed)` once per burst: editors often fire
    several events per save, so the notifications are debounced.

    Nothing is emitted while a dialog or menu is open. Its event loop would
    otherwise deliver a change that rebuilds the tabs underneath the code that
    opened it; the change is held back until the dialog has closed.
    """

    changed = pyqtSignal(set, bool)

    def __init__(self, parent=None, interval=250):
        super().__init__(parent)
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(self.on_dir_changed)
        self.watcher.fileChanged.connect(self.on_file_changed)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(interval)
        self._timer.timeout.connect(self.flush)

        self._dir_dirty = False
        self._dirty_files = set()
        self._holds = 0

    @contextmanager
    def held(self):
        """Hold changes back for a dialog Qt can't see, such as a native one."""
        self._holds += 1
        try:
            yield
        finally:
            self._holds -= 1

    def _busy(self):
        return (self._holds > 0
                or QApplication.activeModalWidget() is not None
                or QApplication.activePopupWidget() is not None)

    def watch(self, directories, files):
        """Re-arm the watcher from scratch on the given paths."""
        if self.watcher.files():
            self.watcher.removePaths(self.watcher.files())
        if self.watcher.directories():
            self.watcher.removePaths(self.watcher.directories())
        paths = list(directories) + list(files)
        if paths:
            self.watcher.addPaths(paths)

    def rearm(self, path):
        """Re-add a path the watcher dropped because the file was replaced."""
        if path not in self.watcher.files():
            self.watcher.addPath(path)

    def watch_folder(self, path):
        """Watch one more folder, if it isn't already."""
        if path not in self.watcher.directories():
            self.watcher.addPath(path)

    def release(self, path):
        """Stop watching a folder and all that is in it; returns what was watched.

        Windows won't move or delete a folder while something in it is watched.
        """
        def inside(watched):
            watched = os.path.normcase(os.path.normpath(watched))
            return watched == top or watched.startswith(top + os.sep)

        top = os.path.normcase(os.path.normpath(path))
        released = [p for p in self.watcher.directories() + self.watcher.files() if inside(p)]
        if released:
            self.watcher.removePaths(released)
        return released

    def resume(self, released):
        """Watch again what `release` returned, as nothing was moved after all."""
        if released:
            self.watcher.addPaths(released)

    def on_dir_changed(self, path):
        self._dir_dirty = True
        self._timer.start()

    def on_file_changed(self, path):
        self._dirty_files.add(path)
        self._timer.start()

    def flush(self):
        if self._busy():
            # Look again shortly; the pending changes stay queued
            self._timer.start()
            return
        if not self._dirty_files and not self._dir_dirty:
            return
        dirty_files = self._dirty_files
        self._dirty_files = set()
        dir_dirty = self._dir_dirty
        self._dir_dirty = False
        self.changed.emit(dirty_files, dir_dirty)
