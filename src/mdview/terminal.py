"""Opening a system terminal in a given directory."""

import os
import re
import shutil
import subprocess
from uuid import uuid4

# Tried in order. Most emulators inherit the working directory from the
# process that spawns them, but the ones that talk to a session daemon
# (gnome-terminal, tilix, …) need to be told explicitly.
TERMINALS = [
    ("gnome-terminal", ["--working-directory={dir}"]),
    ("konsole", ["--workdir", "{dir}"]),
    ("xfce4-terminal", ["--working-directory={dir}"]),
    ("tilix", ["--working-directory={dir}"]),
    ("mate-terminal", ["--working-directory={dir}"]),
    ("terminator", ["--working-directory={dir}"]),
    ("kitty", ["--directory", "{dir}"]),
    ("alacritty", ["--working-directory", "{dir}"]),
    ("wezterm", ["start", "--cwd", "{dir}"]),
    ("ptyxis", ["--new-window", "--working-directory={dir}"]),
    ("x-terminal-emulator", []),
    ("xterm", []),
]
# On Windows: Windows Terminal, or else a plain console window
WINDOWS_TERMINALS = [
    ("wt", ["-d", "{dir}"]),
    ("powershell", []),
    ("cmd", []),
]


def is_running(bus_name):
    """Whether an app with this name on the session bus is already open."""
    from PyQt6.QtDBus import QDBusConnection
    bus = QDBusConnection.sessionBus().interface()
    return bus is not None and bus.isServiceRegistered(bus_name).value() is True


def extra_args(name):
    """Arguments a terminal needs only in some situations."""
    # Starting up, Ptyxis also opens its usual window, in the home folder or
    # wherever its last session was; a standalone one opens only what's asked
    if name == "ptyxis" and not is_running("org.gnome.Ptyxis"):
        return ["--standalone"]
    return []


def as_own_app(command):
    """`command`, wrapped to run as an app of its own.

    The desktop files whatever a program starts under that program: system
    monitors would add the terminal, and all that runs in it, to MdView's
    memory. A systemd scope of its own keeps the two apart. Without systemd
    the command is returned as it is.
    """
    runner = shutil.which("systemd-run")
    manager = os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), "systemd", "private")
    if runner is None or not os.path.isabs(manager) or not os.path.exists(manager):
        return command
    # The real program's name, not that of a link such as x-terminal-emulator
    name = re.sub(r"[^A-Za-z0-9_.]", "_", os.path.basename(os.path.realpath(command[0])))
    return [runner, "--user", "--scope", "--quiet", "--collect", "--slice=app.slice",
            f"--unit=app-{name}-{uuid4().hex[:12]}.scope", "--"] + command


def _open_windows_terminal(directory):
    for name, args in WINDOWS_TERMINALS:
        path = shutil.which(name)
        if not path:
            continue
        # A bare ; separates commands in Windows Terminal's arguments
        command = [path] + [arg.format(dir=directory.replace(";", "\\;")) for arg in args]
        try:
            subprocess.Popen(command, cwd=directory,
                             creationflags=subprocess.CREATE_NEW_CONSOLE)
        except OSError:
            continue
        return name
    return None


def open_terminal(directory):
    """Open a new terminal window in `directory`; returns the command used, or None."""
    if os.name == "nt":
        return _open_windows_terminal(directory)
    for name, args in TERMINALS:
        path = shutil.which(name)
        if not path:
            continue
        command = [path] + extra_args(name) + [arg.format(dir=directory) for arg in args]
        try:
            # start_new_session so closing MdView doesn't take the shell with it
            subprocess.Popen(as_own_app(command), cwd=directory, start_new_session=True)
        except OSError:
            continue
        return name
    return None
