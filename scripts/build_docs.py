#!/usr/bin/env python3
# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Build the documentation site in every language (needs ``docs/requirements.txt``).

The English pages go in the output folder and each translation in a folder with its code (``it/``,
``fr/``...), with the same names: every page has the links to itself in the other languages.
Every warning of Sphinx is an error; the exit code is 1 if a language is not built.

Examples:
    python scripts/build_docs.py
    python scripts/build_docs.py /tmp/site --languages en,it
"""

import argparse
import concurrent.futures
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
sys.path.insert(0, str(DOCS / "_ext"))

from ola_docs import LANGUAGES  # noqa: E402  (docs/_ext)


def command(language: str, site: Path, switcher: bool, jobs: int = 1) -> list:
    """The command that builds a language of the site: every page (``-a``), or the menus of those
    that have not changed would stay old."""
    first = next(iter(LANGUAGES))
    folder = site if language == first else site / language
    options = ["-A", "switcher=1"] if switcher else []
    work = site.parent / "doctrees" / language  # what Sphinx keeps: not to be published
    return [sys.executable, "-m", "sphinx", "-W", "--keep-going", "-q", "-a", "-j",
            str(jobs), "-D", f"language={language}", *options, "-d", str(work), str(DOCS),
            str(folder)]  # fmt: skip


def build(language: str, site: Path, switcher: bool, jobs: int = 1) -> bool:
    """Build a language; what Sphinx says is printed when it is done."""
    done = subprocess.run(command(language, site, switcher, jobs), cwd=ROOT, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)  # fmt: skip
    state = "ok" if done.returncode == 0 else f"FAILED (exit code {done.returncode})"
    print(f"{done.stdout}{language}: {state}", flush=True)
    return done.returncode == 0


def main(argv=None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("site", nargs="?", type=Path, default=DOCS / "_build" / "html")
    parser.add_argument("--languages", default=",".join(LANGUAGES), help="codes, comma separated")
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1))
    args = parser.parse_args(argv)
    languages = [code.strip() for code in args.languages.split(",")]
    unknown = [code for code in languages if code not in LANGUAGES]
    if unknown:
        parser.error(f"no such language: {', '.join(unknown)}")
    site = args.site.resolve()
    switcher = set(languages) == set(LANGUAGES)
    # The first one alone: it writes docs/api/generated/, that the others only read
    ok = build(languages[0], site, switcher, jobs := max(args.jobs, 1))
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        ok = all([ok, *pool.map(lambda code: build(code, site, switcher), languages[1:])])
    print(f"The site is in {site}" if ok else "The site is not complete")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
