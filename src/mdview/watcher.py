"""Debounced file-system watching for the docs folder."""

from PyQt6.QtCore import QFileSystemWatcher, QObject, QTimer, pyqtSignal


class DocsWatcher(QObject):
    """Watches the docs folder and the open files.

    Emits `changed(dirty_files, dir_changed)` once per burst: editors often fire
    several events per save, so the notifications are debounced.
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

    def watch(self, directory, files):
        """Re-arm the watcher from scratch on the given paths."""
        if self.watcher.files():
            self.watcher.removePaths(self.watcher.files())
        if self.watcher.directories():
            self.watcher.removePaths(self.watcher.directories())
        if directory:
            self.watcher.addPath(directory)
        for path in files:
            self.watcher.addPath(path)

    def rearm(self, path):
        """Re-add a path the watcher dropped because the file was replaced."""
        if path not in self.watcher.files():
            self.watcher.addPath(path)

    def on_dir_changed(self, path):
        self._dir_dirty = True
        self._timer.start()

    def on_file_changed(self, path):
        self._dirty_files.add(path)
        self._timer.start()

    def flush(self):
        dirty_files = self._dirty_files
        self._dirty_files = set()
        dir_dirty = self._dir_dirty
        self._dir_dirty = False
        self.changed.emit(dirty_files, dir_dirty)
