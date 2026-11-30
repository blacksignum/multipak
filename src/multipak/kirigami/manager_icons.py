# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Resolve existing application icons without launching or querying containers."""

import configparser
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QIcon

GENERIC_ICON = QUrl.fromLocalFile(
    str(Path(__file__).with_name("assets") / "application.svg")
).toString()
_GENERIC_NAMES = {"application-x-executable", "application-x-generic", "waydroid"}


def _source(value):
    if not value or value in _GENERIC_NAMES:
        return ""
    path = Path(value)
    if value.startswith("file:"):
        url = QUrl(value)
        if not url.isLocalFile():
            return ""
        path = Path(url.toLocalFile())
    if path.is_absolute():
        if path.is_file() and not QIcon(str(path)).pixmap(32, 32).isNull():
            return QUrl.fromLocalFile(str(path)).toString()
        return ""
    if "/" not in value and not QIcon.fromTheme(value).pixmap(32, 32).isNull():
        return value
    return ""


def application_icon(store, transaction):
    launchers = []
    for name in transaction.launchers:
        try:
            launchers.append(store.launcher(transaction, name))
        except ValueError:
            continue
    # Direct system installations may use a system launcher rather than an export.
    package = transaction.package_name
    if transaction.method == "system" and Path(package).name == package:
        launchers.extend(
            Path(directory) / (package + ".desktop")
            for directory in ("/usr/local/share/applications", "/usr/share/applications")
        )
    for path in launchers:
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            parser.read(path, encoding="utf-8")
            icon = _source(parser.get("Desktop Entry", "Icon", fallback="").replace("\\\\", "\\"))
            if icon:
                return icon
        except (OSError, UnicodeError, ValueError, configparser.Error):
            continue
    # AppImage icons are stored with the managed copy, not with the installation record.
    directories = [store.directory(transaction.id)]
    if transaction.method == "appimage":
        try:
            directories.insert(0, store.appimage_directory(transaction.id))
        except (OSError, ValueError):
            pass
    for directory in directories:
        for extension in (".png", ".svg"):
            icon = _source(str(directory / ("icon" + extension)))
            if icon:
                return icon
    return _source(package) or GENERIC_ICON


def application_name(store, transaction):
    """Prefer the launcher title to the package identifier."""
    from multipak.localization import current_language

    language = current_language().replace("-", "_")
    for name in transaction.launchers:
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            parser.read(store.launcher(transaction, name), encoding="utf-8")
            for key in (f"Name[{language}]", f"Name[{language.split('_')[0]}]", "Name"):
                value = parser.get("Desktop Entry", key, fallback="").strip()
                if value:
                    container = (
                        transaction.android_environment_label
                        if transaction.method == "waydroid"
                        else transaction.container
                    )
                    for suffix in (f" ({container})", f" — {container}"):
                        if container and value.endswith(suffix):
                            return value[: -len(suffix)]
                    return value
        except (OSError, UnicodeError, ValueError, configparser.Error):
            continue
    return transaction.package_name


# Android launchers point to icons under this folder, which the Flatpak cannot read.
ANDROID_ICONS = Path("/var/lib/multipak-waydroid/instances")
MAX_ANDROID_ICON = 2 * 1024 * 1024


def cache_android_icons(runner, store, transactions):
    """Copy each Android app's launcher icon next to its record, read through the host,
    so the list can show it. Run in the background: it reads files on the host."""
    for transaction in transactions:
        if transaction.method != "waydroid":
            continue
        try:
            target = store.directory(transaction.id) / "icon.png"
        except (OSError, ValueError):
            continue
        if target.is_file():
            continue
        for name in transaction.launchers:
            parser = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                parser.read(store.launcher(transaction, name), encoding="utf-8")
                path = Path(parser.get("Desktop Entry", "Icon", fallback=""))
                if (
                    not path.is_absolute()
                    or ".." in path.parts
                    or path.suffix != ".png"
                    or not path.is_relative_to(ANDROID_ICONS)
                    or path.is_file()
                ):
                    continue
                data = runner.run(
                    ["cat", str(path)], binary=True, timeout=10, output_limit=MAX_ANDROID_ICON
                )
                if data.startswith(b"\x89PNG\r\n\x1a\n"):
                    target.write_bytes(data)
                    break
            except Exception:  # noqa: BLE001 - the generic icon is shown instead
                continue
