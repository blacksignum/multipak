# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Flatpak file activation uses the sandbox identity that receives portal permissions."""

import configparser
import importlib.util
import json
from pathlib import Path

import pytest

from multipak import host, launcher
from multipak.metadata import inspect_package

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "arguments,expected",
    [
        ([], ["--manager"]),
        (["--page", "update"], ["--manager", "--page", "update"]),
        (
            ["file:///run/user/1000/doc/test/file.AppImage"],
            ["file:///run/user/1000/doc/test/file.AppImage"],
        ),
        (["/tmp/a package.deb"], ["/tmp/a package.deb"]),
        (["snap://hello"], ["snap://hello"]),
    ],
)
def test_shared_desktop_routes_files_without_changing_the_argument(
    monkeypatch, arguments, expected
):
    calls = []
    monkeypatch.setattr(launcher.sys, "argv", ["multipak-open", *arguments])
    monkeypatch.setattr(launcher, "_launch", calls.append)
    launcher.desktop_main()
    assert calls == [expected]


def test_flatpak_exports_one_file_handler_with_the_actual_app_id(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "flatpak_install_files", ROOT / "packaging/install_flatpak.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "PREFIX", tmp_path)
    applications = tmp_path / "share/applications"
    applications.mkdir(parents=True)
    installer = applications / f"{host.APP_ID}.installer.desktop"
    installer.write_text("from an older build")
    module.install_desktop_files()
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read(applications / f"{host.APP_ID}.desktop")
    entry = parser["Desktop Entry"]
    assert entry["Exec"] == "multipak-open %u"
    assert "application/vnd.appimage;" in entry["MimeType"]
    assert "application/vnd.debian.binary-package;" in entry["MimeType"]
    assert "application/vnd.android.package-archive;" in entry["MimeType"]
    assert entry.get("NoDisplay", "false") == "false"
    # The installer's windows have their own hidden launcher, which opens no files.
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read(installer)
    window = parser["Desktop Entry"]
    assert window["NoDisplay"] == "true"
    assert window["Icon"] == f"{host.APP_ID}.installer"
    assert window["StartupWMClass"] == f"{host.APP_ID}.installer"
    assert "MimeType" not in window and "%" not in window["Exec"]
    monkeypatch.setattr(host, "is_flatpak", lambda: True)
    assert host.installer_desktop_id() == host.APP_ID
    manifest = json.loads((ROOT / "packaging/io.github.blacksignum.multipak.json").read_text())
    assert manifest["command"] == "multipak-open"
    assert manifest["app-id"] == host.installer_desktop_id()


@pytest.mark.parametrize("base", ["/run/flatpak/doc", "/run/user/1000/doc"])
def test_missing_portal_file_has_a_recovery_message(monkeypatch, base):
    def missing(*args, **kwargs):
        raise FileNotFoundError("fixture portal grant is absent")

    monkeypatch.setattr(Path, "resolve", missing)
    with pytest.raises(ValueError, match="select the original package again"):
        inspect_package(Path(base) / "unshared" / "demo.AppImage", None)


def test_missing_regular_file_keeps_its_original_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        inspect_package(tmp_path / "missing.deb", None)
