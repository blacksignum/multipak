#!/usr/bin/env python3
# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Install the application and desktop exports into the Flatpak build tree."""

import json
import re
import shutil
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = Path("/app")
APP_ID = "io.github.blacksignum.multipak"


def install(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def bundled_versions():
    """Versions of the libraries the manifest builds, shown in the About window."""
    manifest = json.loads((ROOT / "packaging" / f"{APP_ID}.json").read_text(encoding="utf-8"))
    found = {}

    def walk(modules):
        for module in modules:
            if not isinstance(module, dict):
                continue
            for source in module.get("sources", []):
                url = source.get("url", "") if isinstance(source, dict) else ""
                version = re.search(r"[v-](\d+(?:\.\d+)+)\.tar\.", url)
                if version:
                    found.setdefault(module["name"], version[1])
            walk(module.get("modules", []))

    walk(manifest.get("modules", []))
    return found


def install_desktop_files():
    """File activation must use the sandbox app ID, not a secondary desktop ID.

    Portals may grant a forwarded document to the selected desktop ID. A separate
    .installer ID cannot read that grant from the actual Flatpak sandbox.
    """
    manager = (ROOT / "data/io.github.multipak.manager.desktop").read_text()
    installer = (ROOT / "data/io.github.multipak.installer.desktop").read_text()
    text = manager.replace("io.github.multipak.manager", APP_ID)
    text = text.replace("Exec=multipak-manager\n", "Exec=multipak-open %u\n")
    text = text.replace(f"Icon={APP_ID}\n", f"Icon={APP_ID}.manager\n")
    mimes = next(line for line in installer.splitlines() if line.startswith("MimeType="))
    text += mimes + "\n"
    target = PREFIX / "share/applications" / f"{APP_ID}.desktop"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    # The installer's windows carry this ID, so the taskbar shows the installer's icon. It is
    # hidden and opens no files: file activation stays with the sandbox app ID above.
    window = "".join(
        line + "\n"
        for line in installer.replace("io.github.multipak.installer", f"{APP_ID}.installer")
        .replace("Exec=multipak-installer %u", "Exec=multipak-installer")
        .splitlines()
        if not line.startswith("MimeType=")
    )
    (target.parent / f"{APP_ID}.installer.desktop").write_text(window, encoding="utf-8")


def main():
    packages = Path(sysconfig.get_path("purelib", vars={"base": str(PREFIX)}))
    shutil.copytree(
        ROOT / "src/multipak",
        packages / "multipak",
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )
    for name, module, function in (
        ("multipak-manager", "launcher", "manager_main"),
        ("multipak-open", "launcher", "desktop_main"),
        ("multipak-installer", "launcher", "main"),
        ("multipak-android", "android.launcher", "main"),
        ("multipak-appimage", "appimage.launcher", "main"),
        ("multipak-snap", "snap.launcher", "main"),
    ):
        target = PREFIX / "bin" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            f"#!/usr/bin/python3\nfrom multipak.{module} import {function}\n"
            f"raise SystemExit({function}())\n",
            encoding="utf-8",
        )
        target.chmod(0o755)
    install_desktop_files()
    for role in ("manager", "installer"):
        icon_id = f"{APP_ID}.{role}"
        for extension, size in (("svg", "scalable"), ("png", "256x256")):
            install(
                ROOT / "src/multipak/kirigami/assets" / f"multipak-{role}.{extension}",
                PREFIX / "share/icons/hicolor" / size / "apps" / f"{icon_id}.{extension}",
            )
    for extension, size in (("svg", "scalable"), ("png", "256x256")):
        asset = "multipak.svg" if extension == "svg" else "multipak-installer.png"
        install(
            ROOT / "src/multipak/kirigami/assets" / asset,
            PREFIX / "share/icons/hicolor" / size / "apps" / f"{APP_ID}.{extension}",
        )
    install(
        ROOT / "src/multipak/assets/multipak-packages.xml",
        PREFIX / "share/mime/packages" / f"{APP_ID}.packages.xml",
    )
    install(
        ROOT / "src/multipak/assets/multipak-android.xml",
        PREFIX / "share/mime/packages" / f"{APP_ID}.android.xml",
    )
    install(
        ROOT / "src/multipak/assets/multipak-snap.xml",
        PREFIX / "share/mime/packages" / f"{APP_ID}.snap.xml",
    )
    install(
        ROOT / "packaging" / f"{APP_ID}.metainfo.xml",
        PREFIX / "share/metainfo" / f"{APP_ID}.metainfo.xml",
    )
    versions = PREFIX / "share/multipak/bundled-versions.json"
    versions.parent.mkdir(parents=True, exist_ok=True)
    versions.write_text(json.dumps(bundled_versions(), indent=2) + "\n", encoding="utf-8")
    for name in ("LICENSE", "NOTICE"):
        install(ROOT / name, PREFIX / "share/licenses" / APP_ID / name)
    for text in sorted((ROOT / "LICENSES").glob("*.txt")):
        install(text, PREFIX / "share/licenses" / APP_ID / "LICENSES" / text.name)


if __name__ == "__main__":
    main()
