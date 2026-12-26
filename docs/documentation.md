# Building this documentation

The documentation site is made with [Sphinx](https://www.sphinx-doc.org/) from the Markdown files of `docs/`
([MyST](https://myst-parser.readthedocs.io/) reads them) and from the docstrings of `ola/`. The files are the
same that are read on GitHub: there is no second copy of the text for the site.

## Build it

Python 3.11 or newer. From the root of the repository:

```bash
pip install -r docs/requirements.txt
python scripts/build_docs.py                   # every language
python scripts/build_docs.py --languages en    # only English, while writing
```

Then open `docs/_build/html/index.html`. Every warning is an error, as in the CI: a page that is in no
menu, a link to a page or to a heading that does not exist, an example that is not valid JSON, a docstring that
cannot be read. The API reference imports `ola/`: neither PyQt6 nor the instrument library is needed.

## What is where

| File | What it is |
|---|---|
| `docs/index.md` | the home page and the menu of the site |
| `docs/*.md`, `docs/proposals/*.md` | the guides |
| `docs/error-codes.md`, `docs/plan.md`, `docs/test-status.md` | pages that include `ERROR_CODES.md`, `PLAN.md` and a section of `README.md` |
| `docs/api/index.rst` | the modules of `ola/`, by subject; `docs/api/generated/` is written by the build |
| `docs/conf.py`, `docs/_ext/ola_docs.py`, `docs/_templates/` | the configuration, the extension for links and docstrings, the page of a module |
| `docs/locale/<language>/` | the translations of the guides ([below](#languages)) |
| `docs/images/` | the diagrams and the windows of the program ([below](#pictures)) |
| `docs/_static/` | the style and the script of the site: the choice of the language, the pictures |
| `docs/requirements.txt` | the packages of the build |

## Writing

* **A new guide**: a file in `docs/`, and its name in one of the menus (`toctree`) of `docs/index.md`. The pages for who works on the
  program are in the menu at the end of `docs/developer-guide.md`.
* **The guide of a measurement** has the same sections as the others ([below](#the-guide-of-a-measurement)).
* **A new module of `ola/`**: its name in `docs/api/index.rst`.
* **Links**: write them for GitHub, relative to the file (`../ola/limits.py`, `vna.md#common-parameters-of-the-vna-measurements`).
  On the site a link to a module of `ola/` opens its page of the [API reference](api/index.rst), and a link to any other
  file of the repository opens the file on GitHub.
* **Docstrings** are plain text: ` ``name`` ` for code, and an indented block after an empty line for an example or a table.
* **Notes**: the `> [!NOTE]` and `> [!WARNING]` blocks of GitHub work on the site too.

`tests/test_docs_site.py` checks the menus and the links without Sphinx; the CI job *Documentation* builds the
site and keeps it as an artifact of the run (see [Continuous integration](CI.md)).

## The guide of a measurement

Who measures reads from the top and stops when the measurement works; who writes the file by hand or adds an instrument starts from the
bottom. Every guide has the same sections, in this order ([the one of the filter](filter.md) is a good example):

1. what the measurement tells, in two or three lines, and the picture of the set-up;
2. **What you need**: the instruments, the accessories, what must be known before;
3. **How to measure**: the numbered steps, from the calibration to the results, with the **names of the editor** in *italics* and its picture;
4. **What you get**: the window of a run, and a table of the figures and what they say;
5. **If something is not right**: what one sees (the message of the log, as it is written there) and what to do;
6. **All the settings**: a table with the name in the editor, the name in the file and what it does;
7. **Special cases**: one section each;
8. **Technical details**: the file, how it is computed, the tables of a run, what the instruments must provide, what is not done yet.

What every measurement with a VNA has in common is in [Measuring with a VNA](vna.md): a guide links it. `tests/test_docs_guides.py` checks the
sections, and that every name in the table of the settings is one of the editor, in every language, and is in the file.

## Languages

The guides are written in English; the site has the five languages of the program, chosen under the search box. The
English pages are at the root of the site and the others in `it/`, `fr/`, `es/` and `de/`, with the same names.

A translation is a file for each page, `docs/locale/<language>/LC_MESSAGES/<page>.po`, with every paragraph, title and
cell of a table (`msgid`) and its translation (`msgstr`). It can be edited by hand or with a program such as Poedit or
Weblate. What is not translated is shown in English, and a note at the top of the page says it. The menus are in
`index.po`. The API reference is only in English.

```bash
python scripts/docs_translations.py                      # how much of each page is translated
python scripts/docs_translations.py --add it efficiency  # a new page: its file, to fill in
python scripts/docs_translations.py --update             # after a change of the English pages
```

* **After a change of a guide**, run `--update`: a paragraph that has changed loses its translation, and it is in
  English until somebody translates it again.
* **Keep the code and the links** as they are in the original (`tests/test_docs_images.py` checks it) and use the
  names that the program shows in that language (`frontend/lang/`).

## Pictures

The pictures are made by scripts, so that they can be made again when the program changes, and in every language:
`name.svg` or `name.png` is the English one, `name.it.svg` the Italian one. A page names the English one and the site
takes the one of its language, if it is there.

| Pictures | Script | What it does |
|---|---|---|
| diagrams (`.svg`) | `python scripts/docs_diagrams.py` | draws them. The words in the other languages are in `docs/images/texts.json`. A text that does not fit is an error |
| set-ups of the measurements (`.svg`, in `ola/modules/`) | `python scripts/draw_setups.py` | draws them, once for every language: they have no words. They are the pictures that the program shows before a measurement ([`wiring-images.md`](wiring-images.md)) |
| windows of the program (`.png`) | `python scripts/docs_windows.py` | takes them from the real program on the [simulated bench](simulated-bench.md), in some minutes: for each language, those of the guides it has. It needs PyQt6, the instrument library and Pillow |

`tests/test_docs_images.py` checks that the diagrams are up to date and that every picture is used. It cannot say if
the picture of a window is old: take them again after a change of the window.

## Publishing it

The workflow `.github/workflows/docs.yml` publishes the site on GitHub Pages at every commit on `main`. It does
nothing until Pages is turned on, once, by an administrator of the repository: *Settings → Pages → Build and
deployment → Source: GitHub Actions*. The next commit on `main`, or *Actions → Documentation site → Run workflow*,
publishes it.
