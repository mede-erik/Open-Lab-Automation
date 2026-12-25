# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Configuration of the documentation site (Sphinx); see ``docs/documentation.md``.

pip install -r docs/requirements.txt
python scripts/build_docs.py                                      # the site, in every language
python -m sphinx -W --keep-going -j auto docs docs/_build/html    # only the English pages
"""

import sys
import tomllib
from pathlib import Path

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parent
sys.path[:0] = [str(ROOT), str(DOCS / "_ext")]

import ola_docs  # noqa: E402  (docs/_ext)

project = "Open Lab Automation"
author = "Erik Medeossi"
copyright = "2025-2026, Erik Medeossi"
release = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
version = release

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.viewcode",
    "sphinx_copybutton",
    "ola_docs",
]
templates_path = ["_templates"]
exclude_patterns = ["_build"]

# ----- Markdown (the guides are written for GitHub) -----
myst_enable_extensions = ["alert", "tasklist"]
myst_heading_anchors = 6  # the anchors GitHub gives to the headings: file.md#a-heading

suppress_warnings = [
    "myst.header",  # the section of README.md in test-status.md starts at the third level
    "ref.python",  # the annotation "type" (the builtin) and the attributes called "type"
]

# ----- languages (scripts/build_docs.py builds each one with -D language=<code>) -----
language = next(iter(ola_docs.LANGUAGES))
locale_dirs = ["locale"]
gettext_compact = False  # a catalog for each page
# Typographic quotes only in English: in the translations an apostrophe before bold text or at the
# end of a word (l'**uscita**, un po') would become a closing quote
smartquotes_excludes = {"languages": list(ola_docs.LANGUAGES)[1:], "builders": ["man", "text"]}

# ----- API reference -----
autosummary_generate = True
autodoc_member_order = "bysource"
autodoc_typehints_format = "short"

# ----- HTML -----
html_theme = "furo"
html_title = f"{project} {release}"
html_logo = html_favicon = "../frontend/assets/icons/icona.png"
html_static_path = ["_static"]
html_css_files = ["ola.css"]
html_js_files = ["ola.js"]
html_sidebars = {
    "**": [
        "sidebar/brand.html",
        "sidebar/search.html",
        "sidebar/language.html",  # ours: docs/_templates/
        "sidebar/scroll-start.html",
        "sidebar/navigation.html",
        "sidebar/scroll-end.html",
    ]
}
html_theme_options = {
    "source_repository": ola_docs.GITHUB,
    "source_branch": "main",
    "source_directory": "docs/",
}
