# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Style classes of the themes: a widget says what it is (``infobox``, ``error``...), the theme
(``frontend/assets/styles/*.qss``) decides the colours, so the text is readable in every theme.
``changing_the_look`` goes around a change of the theme of the whole application."""

import gc
from contextlib import contextmanager
from typing import Iterator

from PyQt6.QtWidgets import QWidget


@contextmanager
def changing_the_look() -> Iterator[None]:
    """Put it around ``setStyleSheet`` and ``setPalette`` of the **application**: the garbage
    collector of Python waits until the change is over.

    Qt goes through all the widgets there are and tells each one, and some windows answer with
    Python code (``RunWindow.changeEvent``). If the collector starts there, it destroys the
    windows that were closed before; Qt still has them in its list and the program crashes.
    """
    running = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if running:
            gc.enable()


def set_class(widget: QWidget, name: str) -> None:
    """Give a widget the style class ``name`` (``QLabel[class="name"]`` in the themes), also when
    it already has another one."""
    widget.setProperty("class", name)
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()
