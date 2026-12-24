# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Shared fixtures of the test suite.

* ``library_path`` / ``library``: the instrument library of the ``Instruments_LIB`` submodule
  (or of a sibling checkout). Tests that use them are skipped when the library is missing, so
  the engine tests still run in a checkout without the submodule.
* ``REPO``: the repository root.

The Qt tests run without a screen (``QT_QPA_PLATFORM=offscreen``).
"""

from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_LIBRARY_CANDIDATES = [
    os.environ.get("OLA_LIBRARY", ""),
    os.path.join(REPO, "Instruments_LIB", "instruments_lib.json"),
    os.path.join(os.path.dirname(REPO), "Instruments_LIB", "instruments_lib.json"),
]
LIBRARY_PATH = next((p for p in _LIBRARY_CANDIDATES if p and os.path.isfile(p)), None)

needs_library = pytest.mark.skipif(LIBRARY_PATH is None, reason="instrument library not available")


@pytest.fixture(scope="session")
def library_path():
    if LIBRARY_PATH is None:
        pytest.skip("instrument library not available (git submodule update --init)")
    return LIBRARY_PATH


@pytest.fixture(scope="session")
def library(library_path):
    from ola.library import Library

    return Library.load(library_path)


def lose_the_answer(handle, name, **with_args):
    """The instrument does the call ``name`` (the first one ``with_args``), then the link breaks:
    the call raises, once."""
    from ola.errors import TransportClosed

    call, left = handle.call, [name]

    def lost(made, **args):
        value = call(made, **args)
        if made in left and with_args.items() <= args.items():
            left.remove(made)
            raise TransportClosed("[TRN-004] connection closed")
        return value

    handle.call = lost


@pytest.fixture(autouse=True)
def look_of_the_application():
    """The main window gives its theme to the whole application: a test that builds it must not
    change the look of the windows of the next one."""
    yield
    widgets = sys.modules.get("PyQt6.QtWidgets")
    app = widgets.QApplication.instance() if widgets else None
    if app is not None and app.property("ola_dark_theme") is not None:
        from frontend.ui.theme_utils import changing_the_look

        app.setProperty("ola_dark_theme", None)
        with changing_the_look():
            app.setStyleSheet("")


@pytest.fixture(autouse=True)
def no_modal_message_box(monkeypatch):
    """A message box waits for a click, so a test must never open one: the ones that check a
    box replace it themselves (their replacement wins), the others get an answer at once."""
    try:
        from PyQt6.QtWidgets import QMessageBox
    except ImportError:  # no Qt in this run: nothing can open a box
        return
    for name in ("warning", "critical", "information", "question"):
        monkeypatch.setattr(
            QMessageBox, name, staticmethod(lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
        )
