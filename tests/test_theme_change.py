# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The garbage collector of Python must not run while the theme of the application changes.

Qt goes through the list of all the widgets; a window that answers with Python code can start the
collector, which destroys the windows closed before while Qt still has to use them: the program
crashed (seen in the test suite, in ``QApplication.setStyleSheet``).
"""

import gc
import os
import subprocess
import sys

import pytest

pytest.importorskip("PyQt6")

from frontend.ui.theme_utils import changing_the_look  # noqa: E402
from tests.conftest import REPO  # noqa: E402

pytestmark = pytest.mark.gui

# In a process of its own: without the cure it is the process that dies, not a test that fails.
PROGRAM = """
import gc
from types import SimpleNamespace

from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from frontend.ui.main_window import MainWindow


class Answering(QWidget):
    "Like a run window: it answers to the change with Python code, enough to start the collector."

    def changeEvent(self, event):
        super().changeEvent(event)
        self.notes = [[n] for n in range(5000)]


def closed_window():
    "A window that was closed and that nobody uses: only the collector can destroy it."
    window = QWidget()
    column = QVBoxLayout(window)
    for n in range(10):
        column.addWidget(QLabel(str(n)))
    window.show()
    window.close()
    window.itself = window


def change(function):
    gc.disable()
    for _ in range(50):
        closed_window()
    before = len(app.allWidgets())
    # the collector starts by itself after the next 6000 objects: not while the file of the theme
    # is read, but at the first windows that answer
    gc.set_threshold(gc.get_count()[0] + 6000)
    gc.enable()
    function()
    assert gc.isenabled()
    gc.collect()
    assert len(app.allWidgets()) <= before - 500  # they could be destroyed, and now they are


app = QApplication([])
windows = [Answering() for _ in range(10)]
for window in windows:
    window.show()
change(lambda: MainWindow.load_theme_file(SimpleNamespace(), "dark_theme.qss"))
assert "QWidget" in app.styleSheet()
change(MainWindow.clear_theme)
assert app.styleSheet() == ""
print("alive")
"""


def test_the_theme_changes_with_closed_windows_still_to_destroy():
    done = subprocess.run(
        [sys.executable, "-c", PROGRAM],
        cwd=REPO,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": REPO},
        capture_output=True,
        text=True,
        timeout=100,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.split()[-1] == "alive"


def test_the_collector_starts_again_after_the_change():
    assert gc.isenabled()
    with changing_the_look():
        assert not gc.isenabled()
    assert gc.isenabled()
    with pytest.raises(ValueError):
        with changing_the_look():
            raise ValueError("a theme that cannot be applied")
    assert gc.isenabled()


def test_a_collector_that_was_off_stays_off():
    gc.disable()
    try:
        with changing_the_look():
            pass
        assert not gc.isenabled()
    finally:
        gc.enable()
