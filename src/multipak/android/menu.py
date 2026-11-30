# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Group managed Android shortcuts using the freedesktop menu merge mechanism."""

import configparser
import json
import re
import shlex
from pathlib import Path
from xml.sax.saxutils import escape

from multipak import host


def matches_shortcut(path, expected):
    """Confirm that a generated launcher starts the expected Android app."""
    if path.is_symlink():
        return False
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(path, encoding="utf-8")
        entry = parser["Desktop Entry"]
        args = shlex.split(entry.get("Exec", ""))
        return (
            entry.get("Type") == "Application"
            and bool(args)
            and Path(args[0]).name == Path(expected[0]).name
            and args[1:] == expected[1:]
        )
    except (OSError, UnicodeError, ValueError, KeyError, configparser.Error):
        return False


def register_shortcut(applications, filename=None):
    if filename is not None and not re.fullmatch(r"[A-Za-z0-9_.-]+\.desktop", filename):
        raise ValueError("Invalid Android desktop filename")
    data, config = host.directories()
    index = data / "multipak/android-shortcuts.json"
    try:
        names = json.loads(index.read_text())
    except (OSError, ValueError):
        names = []
    names = names if isinstance(names, list) else []
    names = sorted(
        {
            *((filename,) if filename else ()),
            *(
                n
                for n in names
                if isinstance(n, str)
                and re.fullmatch(r"[A-Za-z0-9_.-]+\.desktop", n)
                and (applications / n).is_file()
            ),
        }
    )
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text(json.dumps(names))
    directory = data / "desktop-directories/multipak-android.directory"
    directory.parent.mkdir(parents=True, exist_ok=True)
    icon = data / "icons/hicolor/256x256/apps/multipak-waydroid.png"
    icon_name = str(icon) if icon.is_file() else "waydroid"
    directory.write_text(f"[Desktop Entry]\nType=Directory\nName=Waydroid\nIcon={icon_name}\n")
    merged = config / "menus/applications-merged/multipak-android.menu"
    merged.parent.mkdir(parents=True, exist_ok=True)
    include = "".join("<Filename>" + escape(n) + "</Filename>" for n in names)
    text = (
        "<!DOCTYPE Menu PUBLIC '-//freedesktop//DTD Menu 1.0//EN' "
        "'http://www.freedesktop.org/standards/menu-spec/1.0/menu.dtd'>\n"
        "<Menu><Name>Applications</Name><Menu><Name>Waydroid</Name>"
        "<Directory>multipak-android.directory</Directory><Include>"
        "<Category>X-WayDroid-App</Category>" + include + "</Include></Menu></Menu>\n"
    )
    merged.write_text(text)
    # Plasma's menu prefix is plasma-; the unprefixed merge is used by other desktops.
    plasma = config / "menus/plasma-applications-merged/multipak-android.menu"
    plasma.parent.mkdir(parents=True, exist_ok=True)
    plasma.write_text(text)


def register_installed(store=None):
    """Register already installed Android apps without contacting Android."""
    from multipak.store import Store

    store = store or Store()
    records = [
        tx for tx in store.transactions() if tx.method == "waydroid" and tx.status == "installed"
    ]
    register_shortcut(store.applications)
    for path in store.applications.glob("*.desktop"):
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            parser.read(path, encoding="utf-8")
            entry = parser["Desktop Entry"]
            if entry.get("Hidden", "false").lower() == "true":
                continue
            args = shlex.split(entry.get("Exec", ""))
            for tx in records:
                expected = (
                    ["--instance", tx.android_instance_id, "app", "launch", tx.android_package_id]
                    if tx.android_instance_id
                    else ["app", "launch", tx.android_package_id]
                )
                executable = "multipak-waydroid" if tx.android_instance_id else "waydroid"
                if args and args[1:] == expected and Path(args[0]).name == executable:
                    register_shortcut(store.applications, path.name)
                    break
        except (OSError, UnicodeError, ValueError, KeyError, configparser.Error):
            continue


if __name__ == "__main__":
    register_installed()
