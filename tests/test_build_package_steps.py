# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""The steps of scripts/build_package.py with the outside world replaced: the GitHub API, the
commands it runs (PyInstaller, git, maturin, Inno Setup, nfpm) and the folders it writes in. They
catch what only shows at the next release: a step that names the wrong file, a missing check, a
version that is not passed on."""

from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from tests.conftest import REPO


@pytest.fixture
def build(monkeypatch, tmp_path):
    path = os.path.join(REPO, "scripts", "build_package.py")
    spec = importlib.util.spec_from_file_location("build_package_steps", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(module, "BUNDLE_PARENT", root / "dist-package")
    monkeypatch.setattr(module, "BUNDLE", root / "dist-package" / "OpenLabAutomation")
    monkeypatch.setattr(module, "WORK", root / "build-package")
    monkeypatch.setattr(module, "RELEASE_DIR", root / "dist-release")
    monkeypatch.setattr(module, "SPEC", root / "ola.spec")
    return module


@pytest.fixture
def commands(build, monkeypatch):
    """The commands the steps would run, recorded instead."""
    seen = []
    monkeypatch.setattr(build, "run", lambda command, cwd=None, env=None: seen.append(
        ([str(c) for c in command], cwd, env)
    ))
    return seen


def make_bundle(build):
    build.BUNDLE.mkdir(parents=True)
    (build.BUNDLE / f"OpenLabAutomation{build.EXE_SUFFIX}").write_text("exe")
    (build.BUNDLE / "data").mkdir()
    (build.BUNDLE / "data" / "file.txt").write_text("x")


def args(**values):
    return argparse.Namespace(**values)


# ----- the GitHub API and the library ----------------------------------------------------------
def test_gh_api_returns_the_value_or_says_why_it_failed(build, monkeypatch):
    def answer(code, out="", err=""):
        return lambda *a, **k: subprocess.CompletedProcess(a, code, out, err)

    monkeypatch.setattr(build.subprocess, "run", answer(0, " abc123\n"))
    assert build.gh_api("repos/x/y", ".sha") == "abc123"
    monkeypatch.setattr(build.subprocess, "run", answer(1, "", "HTTP 404"))
    with pytest.raises(build.BuildError, match="HTTP 404"):
        build.gh_api("repos/x/y", ".sha")
    monkeypatch.setattr(build.subprocess, "run", answer(1))
    with pytest.raises(build.BuildError, match="no output"):
        build.gh_api("repos/x/y", ".sha")


def test_the_library_is_resolved_from_main_or_from_the_latest_release(build, monkeypatch):
    monkeypatch.setattr(build, "library_repo", lambda: "owner/lib")
    asked = []

    def gh(path, jq):
        asked.append(path)
        return {"repos/owner/lib/commits/main": "1234567890abcdef",
                "repos/owner/lib/releases/latest": "v1.2.0",
                "repos/owner/lib/commits/v1.2.0": "fedcba0987654321"}[path]  # fmt: skip

    monkeypatch.setattr(build, "gh_api", gh)
    main = build.resolve_library(build.LIBRARY_MAIN)
    assert main == {"source": "main", "sha": "1234567890abcdef",
                    "label": "main, 1234567 (newest commit)"}  # fmt: skip
    release = build.resolve_library(build.LIBRARY_RELEASE)
    assert release["sha"] == "fedcba0987654321" and "v1.2.0" in release["label"]
    assert "repos/owner/lib/releases/latest" in asked


def test_the_version_and_library_steps_print_key_value_lines(build, monkeypatch, capsys):
    monkeypatch.setattr(build, "check_versions", lambda: "0.3.0")
    build.cmd_version(args(kind="nightly", tag="", sha="abcdef123456", date="20261201"))
    out = capsys.readouterr().out
    assert "version=0.3.0-nightly.20261201.abcdef1" in out and "library=main" in out
    monkeypatch.setattr(build, "resolve_library", lambda source: {
        "source": source, "sha": "s", "label": "l"})  # fmt: skip
    build.cmd_library(args(kind="release", version="0.3.0"))
    out = capsys.readouterr().out
    assert "library_source=release" in out and "library_sha=s" in out and "library_label=l" in out


def test_checkout_library_fetches_the_commit_and_checks_the_file_is_there(
    build, commands, capsys
):
    library = build.ROOT / "Instruments_LIB"
    library.mkdir()
    with pytest.raises(build.BuildError, match="instruments_lib.json"):
        build.cmd_checkout_library(args(sha="abc"))
    (library / "instruments_lib.json").write_text("{}")
    build.cmd_checkout_library(args(sha="abc"))
    fetch = [c[0] for c in commands if "fetch" in c[0]]
    assert fetch and fetch[0][-2:] == ["origin", "abc"]
    assert any("checkout" in c[0] and "FETCH_HEAD" in c[0] for c in commands)
    assert "Instrument library at abc" in capsys.readouterr().out


# ----- helpers ---------------------------------------------------------------------------------
def test_run_stops_the_build_when_a_command_fails(build, capsys):
    build.run([sys.executable, "-c", "pass"])
    assert "+ " in capsys.readouterr().out
    with pytest.raises(build.BuildError, match="code 3"):
        build.run([sys.executable, "-c", "raise SystemExit(3)"])


def test_the_bundle_must_exist_for_the_later_steps(build):
    with pytest.raises(build.BuildError, match="bundle"):
        build.need_bundle()
    make_bundle(build)
    build.need_bundle()
    assert build.platform_label() in ("windows-x64", "linux-x64")


# ----- the steps -------------------------------------------------------------------------------
def test_build_native_installs_the_wheel_it_built_or_says_there_is_none(build, commands):
    wheels = build.ROOT / "native" / "target" / "wheels"
    with pytest.raises(build.BuildError, match="wheel"):
        build.build_native()
    wheels.mkdir(parents=True)
    # the build removes old wheels first: put the new one where maturin would
    original = build.run

    def fake_run(command, cwd=None, env=None):
        commands.append(([str(c) for c in command], cwd, env))
        if "maturin" in command:
            wheels.mkdir(parents=True, exist_ok=True)
            (wheels / "ola_native-0.1-cp313.whl").write_text("w")

    build.run = fake_run
    try:
        build.build_native()
    finally:
        build.run = original
    assert any("maturin" in c[0] for c in commands)
    assert commands[-1][0][-1].endswith("ola_native-0.1-cp313.whl") and "pip" in commands[-1][0]


def test_the_bundle_step_needs_the_library_builds_the_program_and_runs_the_selftest(
    build, commands, monkeypatch
):
    monkeypatch.setattr(build, "check_versions", lambda: "0.3.0")
    with pytest.raises(build.BuildError, match="submodule"):
        build.cmd_bundle(args(native=False))
    library = build.ROOT / "Instruments_LIB"
    library.mkdir()
    (library / "instruments_lib.json").write_text("{}")
    monkeypatch.setattr(build, "need_bundle", lambda: None)
    native = []
    monkeypatch.setattr(build, "build_native", lambda: native.append(True))
    build.cmd_bundle(args(native=False))
    assert not native and "PyInstaller" in commands[0][0]
    assert commands[1][0][0].endswith("ola-selftest" + build.EXE_SUFFIX)
    assert "--expect-native" not in commands[1][0]
    assert commands[1][2]["QT_QPA_PLATFORM"] == "offscreen"
    build.cmd_bundle(args(native=True))
    assert native and "--expect-native" in commands[-1][0]


def test_the_archive_is_a_tar_gz_on_linux_and_a_zip_on_windows(build, monkeypatch, capsys):
    with pytest.raises(build.BuildError):
        build.cmd_archive(args(version="0.3.0"))  # no bundle yet
    make_bundle(build)
    monkeypatch.setattr(build, "IS_WINDOWS", False)
    monkeypatch.setattr(build, "platform_label", lambda: "linux-x64")
    build.cmd_archive(args(version="0.3.0"))
    tar_path = build.RELEASE_DIR / "OpenLabAutomation-0.3.0-linux-x64.tar.gz"
    with tarfile.open(tar_path) as archive:
        assert "OpenLabAutomation/data/file.txt" in archive.getnames()
    monkeypatch.setattr(build, "IS_WINDOWS", True)
    monkeypatch.setattr(build, "platform_label", lambda: "windows-x64")
    build.cmd_archive(args(version="0.3.0"))
    with zipfile.ZipFile(build.RELEASE_DIR / "OpenLabAutomation-0.3.0-windows-x64.zip") as archive:
        assert "OpenLabAutomation/data/file.txt" in archive.namelist()
    assert "Written" in capsys.readouterr().out


def test_the_installer_is_built_on_windows_from_a_numeric_version(build, commands, monkeypatch):
    monkeypatch.setattr(build, "IS_WINDOWS", False)
    with pytest.raises(build.BuildError, match="Windows"):
        build.cmd_installer(args(version="0.3.0", iscc=""))
    monkeypatch.setattr(build, "IS_WINDOWS", True)
    monkeypatch.setattr(build, "EXE_SUFFIX", ".exe")
    make_bundle(build)
    monkeypatch.setattr(build.shutil, "which", lambda name: None)
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(build.BuildError, match="Inno Setup"):
        build.cmd_installer(args(version="0.3.0", iscc=""))
    with pytest.raises(build.BuildError, match="X.Y.Z"):
        build.cmd_installer(args(version="next", iscc="ISCC.exe"))
    build.cmd_installer(args(version="0.3.0-nightly.20261201.abc1234", iscc="ISCC.exe"))
    command = commands[-1][0]
    assert command[0] == "ISCC.exe" and "/DAppVersionNumeric=0.3.0.0" in command
    assert "/DAppVersion=0.3.0-nightly.20261201.abc1234" in command
    assert any(c.startswith("/DOutputBase=OpenLabAutomation-0.3.0-nightly") for c in command)


def test_the_installer_finds_inno_setup_in_the_program_files(
    build, commands, monkeypatch, tmp_path
):
    monkeypatch.setattr(build, "IS_WINDOWS", True)
    make_bundle(build)
    monkeypatch.setattr(build.shutil, "which", lambda name: None)
    folder = tmp_path / "Program Files"
    iscc = folder / "Inno Setup 6" / "ISCC.exe"
    iscc.parent.mkdir(parents=True)
    iscc.write_text("x")
    monkeypatch.setenv("ProgramFiles(x86)", str(folder))
    build.cmd_installer(args(version="1.0.0", iscc=""))
    assert Path(commands[-1][0][0]) == iscc


def test_the_linux_packages_are_a_deb_and_an_rpm_with_the_version_in_the_environment(
    build, commands, monkeypatch
):
    monkeypatch.setattr(build, "IS_WINDOWS", True)
    with pytest.raises(build.BuildError, match="Linux"):
        build.cmd_linux(args(version="0.3.0", nfpm=""))
    monkeypatch.setattr(build, "IS_WINDOWS", False)
    make_bundle(build)
    monkeypatch.setattr(build.shutil, "which", lambda name: None)
    with pytest.raises(build.BuildError, match="nfpm"):
        build.cmd_linux(args(version="0.3.0", nfpm=""))
    build.cmd_linux(args(version="0.3.0", nfpm="/usr/bin/nfpm"))
    assert [c[0][c[0].index("--packager") + 1] for c in commands] == ["deb", "rpm"]
    targets = [c[0][-1] for c in commands]
    assert targets[0].endswith("open-lab-automation_0.3.0_amd64.deb")
    assert targets[1].endswith("open-lab-automation-0.3.0.x86_64.rpm")
    assert all(c[2]["OLA_VERSION"] == "0.3.0" for c in commands)


# ----- the command line ------------------------------------------------------------------------
def test_main_returns_one_with_the_message_when_a_step_fails(build, capsys):
    assert build.main(["archive", "--version", "0.3.0"]) == 1  # no bundle
    assert "error:" in capsys.readouterr().err


def test_main_runs_the_step_it_is_given(build, monkeypatch, capsys):
    monkeypatch.setattr(build, "check_versions", lambda: "0.3.0")
    assert build.main(["version", "--kind", "dev", "--sha", "abcdef123", "--date", "20261201"]) == 0
    assert "version=0.3.0-dev.20261201.abcdef1" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        build.main(["version", "--kind", "bogus"])  # argparse refuses an unknown kind
