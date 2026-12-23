"""Opening a terminal apart from the app. Run with PYTHONPATH=src."""

import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from mdview import terminal

REAL_TERMINALS = terminal.TERMINALS


class TerminalTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / "my $HOME docs"
        self.folder.mkdir()
        self.report = self.folder / "report"
        program = Path(directory.name) / "faketerm"
        program.write_text('#!/bin/sh\n{ pwd; echo "$1"; cat /proc/self/cgroup; } > report.tmp\n'
                           "mv report.tmp report\n")
        program.chmod(0o755)
        for target, value in (("TERMINALS", [(str(program), ["--dir={dir}"])]),):
            patcher = patch.object(terminal, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def opened(self):
        self.assertIsNotNone(terminal.open_terminal(str(self.folder)))
        end = time.monotonic() + 10
        while not self.report.exists() and time.monotonic() < end:
            time.sleep(0.02)
        return self.report.read_text().splitlines()

    def test_starts_in_the_folder_as_an_app_of_its_own(self):
        where, argument, group = self.opened()
        self.assertEqual(where, str(self.folder))
        self.assertEqual(argument, f"--dir={self.folder}")
        if terminal.as_own_app(["x"]) == ["x"]:
            self.skipTest("no systemd user session here")
        self.assertIn("app-faketerm-", group)

    def test_ptyxis_opens_one_new_window_whether_or_not_it_is_running(self):
        with (patch.object(terminal, "TERMINALS", REAL_TERMINALS),
              patch("mdview.terminal.shutil.which",
                    side_effect=lambda n: "/bin/ptyxis" if n in ("ptyxis", "x-terminal-emulator") else None),
              patch("mdview.terminal.subprocess.Popen") as launch):
            for running in (True, False):
                with patch.object(terminal, "is_running", return_value=running):
                    self.assertEqual(terminal.open_terminal("/docs"), "ptyxis")
                command = launch.call_args.args[0]
                self.assertIn("--new-window", command)
                self.assertIn("--working-directory=/docs", command)
                self.assertEqual("--standalone" in command, not running)

    def test_without_systemd_it_still_starts(self):
        which = shutil.which
        with patch("mdview.terminal.shutil.which",
                   side_effect=lambda name: None if name == "systemd-run" else which(name)):
            self.assertEqual(self.opened()[0], str(self.folder))


if __name__ == "__main__":
    unittest.main()
