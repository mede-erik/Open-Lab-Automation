# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""When Qt ends the process, the log of the CI must say why.

pytest and pytest-qt keep what Qt writes to show it after the test: if the process dies there is
no after. The jobs of ``ci.yml`` run pytest with two options that leave it in the log.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import REPO

pytest.importorskip("PyQt6")
pytest.importorskip("pytestqt")

pytestmark = pytest.mark.gui

DIES = """
def test_dies(qtbot):
    from PyQt6.QtCore import qFatal

    qFatal("the reason of the crash")
"""


def ci_runs():
    """The options that decide what is kept, for every run of the test suite in the CI."""
    text = (Path(REPO) / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    runs = re.findall(r"python -m pytest\b.*", text)
    return [re.findall(r"--capture=\w+|--no-qt-log|(?<= )-s\b", run) for run in runs]


def test_every_run_of_the_ci_has_the_same_options():
    runs = ci_runs()
    assert len(runs) >= 3 and all(run == runs[0] for run in runs), runs


def test_the_reason_of_a_crash_is_in_the_log(tmp_path):
    (tmp_path / "test_dies.py").write_text(DIES, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *ci_runs()[0], "test_dies.py"],
        cwd=tmp_path,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        capture_output=True,
        text=True,
        timeout=100,
    )
    log = done.stdout + done.stderr
    assert done.returncode != 0 and "Fatal Python error" in log
    assert "the reason of the crash" in log
