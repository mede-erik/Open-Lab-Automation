# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The texts of Qt itself (*Yes*, *No*, *Cancel*, *Save*, the menu of a text field) in the
language of the program: they are not in ``frontend/lang``, Qt has its own files."""

from PyQt6.QtCore import QCoreApplication, QLibraryInfo, QTranslator

_installed = {}  # the translator in use: Qt does not keep a reference to it


def use_qt_language(lang: str) -> bool:
    """Show the texts of Qt in ``lang``, in place of the language used before. False if Qt has no
    file for it: its texts are then in English."""
    app = QCoreApplication.instance()
    if app is None:
        return False
    old = _installed.pop("qt", None)
    if old is not None:
        app.removeTranslator(old)
    translator = QTranslator()
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if not translator.load(f"qtbase_{lang}", folder):
        return False
    app.installTranslator(translator)
    _installed["qt"] = translator
    return True
