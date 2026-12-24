# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Translations for the dialogs of a measurement module.

The application's own catalogs (``frontend/lang/<lang>.json``) are shared with other parts of the
program. A measurement module keeps its strings in its own folder instead,
``frontend/lang/modules/<module>/<lang>.json``, so adding or changing them never touches the shared
files. ``CatalogTranslator.t(key)`` looks the key up in the module catalog of the current language,
then in the English one, then in the application's translator, and finally returns the key.
The texts that the engine writes in English (its errors, its log) go through ``engine(text)``.
"""

import json
import os
from typing import Any, Dict, Optional

from frontend.core.engine_texts import engine_text

LANG_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lang", "modules"
)
FALLBACK_LANG = "en"


def load_catalog(module: str, lang: str, root: str = LANG_ROOT) -> Dict[str, str]:
    """The catalog of ``module`` in ``lang`` (empty if there is none or it is unreadable)."""
    try:
        with open(os.path.join(root, module, f"{lang}.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}


class CatalogTranslator:
    """Looks strings up in a module's catalogs, then in English, then in the base translator."""

    def __init__(
        self,
        module: str,
        base: Optional[Any] = None,
        lang: Optional[str] = None,
        root: str = LANG_ROOT,
    ):
        """``base`` is the application's ``Translator`` (anything with ``t(key)`` and, optionally,
        ``current_lang``); ``lang`` overrides the language taken from it."""
        self.module, self.base, self.root = module, base, root
        self.lang = lang or getattr(base, "current_lang", None) or FALLBACK_LANG
        self._catalog = load_catalog(module, self.lang, root)
        self._fallback = load_catalog(module, FALLBACK_LANG, root)

    def set_language(self, lang: str) -> None:
        """Switch language (the catalog is read again)."""
        self.lang = lang
        self._catalog = load_catalog(self.module, lang, self.root)

    def t(self, key: str, **values: Any) -> str:
        """The translated text for ``key``; ``{name}`` placeholders are filled from ``values``. An
        exception, as a value or in place of the key, is a message of the engine: see ``engine``."""
        if isinstance(key, BaseException):
            return self.engine(key)
        values = {k: self.engine(v) if isinstance(v, BaseException) else v
                  for k, v in values.items()}  # fmt: skip
        text = self._catalog.get(key) or self._fallback.get(key)
        if text is None and self.base is not None:
            found = self.base.t(key)
            text = found if found != key else None
        if text is None:
            return key
        try:
            return text.format(**values) if values else text
        except (KeyError, IndexError, ValueError):
            return text

    def engine(self, text: Any) -> str:
        """A text of the engine (an exception, a line of the log of a run) in the language of the
        window; what is not in the catalog of the engine is left as it is."""
        return engine_text(text, self.lang)


class ChainedTranslator:
    """Asks several translators in turn: the first that knows the key answers. A window that is
    a variant of another one (the DUT archive of the registry of components) keeps its own strings
    in its own catalog and falls back on the strings of the first for the rest."""

    def __init__(self, *translators: Any):
        self.translators = translators

    @property
    def lang(self) -> str:
        """The language of the first translator."""
        return getattr(self.translators[0], "lang", FALLBACK_LANG) if self.translators else ""

    def t(self, key: str, **values: Any) -> str:
        """The text of the first translator that has the key, else the key."""
        if isinstance(key, BaseException):
            return self.engine(key)
        for translator in self.translators:
            text = translator.t(key, **values)
            if text != key:
                return text
        return key

    def engine(self, text: Any) -> str:
        """A text of the engine in the language of the window (see ``CatalogTranslator``)."""
        return engine_text(text, self.lang)
