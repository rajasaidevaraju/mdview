"""Opening a system terminal in a given directory."""

import shutil
import subprocess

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
    ("x-terminal-emulator", []),
    ("xterm", []),
]


def open_terminal(directory):
    """Launch a terminal in `directory`; returns the command used, or None."""
    for name, args in TERMINALS:
        path = shutil.which(name)
        if not path:
            continue
        command = [path] + [arg.format(dir=directory) for arg in args]
        try:
            # start_new_session so closing MdView doesn't take the shell with it
            subprocess.Popen(command, cwd=directory, start_new_session=True)
        except OSError:
            continue
        return name
    return None
