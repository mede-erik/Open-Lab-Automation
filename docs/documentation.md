# Building this documentation

The documentation site is made with [Sphinx](https://www.sphinx-doc.org/) from the Markdown files of `docs/`
([MyST](https://myst-parser.readthedocs.io/) reads them) and from the docstrings of `ola/`. The files are the
same that are read on GitHub: there is no second copy of the text for the site.

## Build it

Python 3.11 or newer. From the root of the repository:

```bash
pip install -r docs/requirements.txt
python -m sphinx -W --keep-going -j auto docs docs/_build/html
```

Then open `docs/_build/html/index.html`. `-W` makes every warning an error, as in the CI: a page that is in no
menu, a link to a page or to a heading that does not exist, an example that is not valid JSON, a docstring that
cannot be read. The API reference imports `ola/`: neither PyQt6 nor the instrument library is needed.

## What is where

| File | What it is |
|---|---|
| `docs/index.md` | the home page and the menu of the site |
| `docs/*.md`, `docs/proposals/*.md` | the guides |
| `docs/error-codes.md`, `docs/plan.md`, `docs/test-status.md` | pages that include `ERROR_CODES.md`, `PLAN.md` and a section of `README.md` |
| `docs/api/index.rst` | the modules of `ola/`, by subject; `docs/api/generated/` is written by the build |
| `docs/wiki/*.md` | the pages of the GitHub wiki |
| `docs/conf.py`, `docs/_ext/ola_docs.py`, `docs/_templates/` | the configuration, the extension for links and docstrings, the page of a module |
| `docs/requirements.txt` | the packages of the build |

The wiki joins the guides in longer pages, and has some pages of its own (installation, quick start, glossary...).
The site shows only the second kind: a wiki page with a line *Source in the repository* is a copy of a guide and is
left out, and the links to it go to the guide.

## Writing

* **A new guide**: a file in `docs/`, and its name in one of the menus (`toctree`) of `docs/index.md`.
* **A new module of `ola/`**: its name in `docs/api/index.rst`.
* **Links**: write them for GitHub, relative to the file (`../ola/limits.py`, `vna-calls.md#common-parameters-of-the-vna-measurements`).
  On the site a link to a module of `ola/` opens its page of the [API reference](api/index.rst), and a link to any other
  file of the repository opens the file on GitHub.
* **Docstrings** are plain text: ` ``name`` ` for code, and an indented block after an empty line for an example or a table.
* **Notes**: the `> [!NOTE]` and `> [!WARNING]` blocks of GitHub work on the site too.

`tests/test_docs_site.py` checks the menus and the links without Sphinx; the CI job *Documentation* builds the
site and keeps it as an artifact of the run (see [Continuous integration](CI.md)).

## Publishing it

The workflow `.github/workflows/docs.yml` publishes the site on GitHub Pages at every commit on `main`. It does
nothing until Pages is turned on, once, by an administrator of the repository: *Settings → Pages → Build and
deployment → Source: GitHub Actions*. The next commit on `main`, or *Actions → Documentation site → Run workflow*,
publishes it.
