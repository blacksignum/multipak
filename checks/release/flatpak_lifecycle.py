# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Run a disposable AppImage lifecycle with the installed Flatpak's own backend."""

import json
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from multipak import host
from multipak.appimage import installer
from multipak.engine import Engine
from multipak.metadata import inspect_package
from multipak.store import Store


def verify(first, second):
    originals = (first.read_bytes(), second.read_bytes())
    with tempfile.TemporaryDirectory(prefix="multipak-lifecycle-") as directory:
        root = Path(directory)
        sentinel = root / "personal-file"
        sentinel.write_text("preserve me")
        store = Store(root / "installations", root / "applications")
        engine = Engine(store, threading.Event())
        transaction = engine.install_appimage(inspect_package(first, engine.runner))
        managed = store.appimage_directory(transaction.id)
        shortcut = store.launcher(transaction, transaction.launchers[0])
        if host.APP_ID not in shortcut.read_text():
            raise RuntimeError("The AppImage shortcut does not target the installed Flatpak ID")
        execution = subprocess.check_output([str(managed / "AppDir/AppRun")], text=True)
        if execution.strip() != "multipak-smoke-1":
            raise RuntimeError("The installed AppImage did not execute")
        staged = managed / "download.AppImage"
        shutil.copyfile(second, staged)
        updated = installer.update(engine, transaction.id, staged)
        execution = subprocess.check_output([str(managed / "AppDir/AppRun")], text=True)
        if updated.package_version != "2" or execution.strip() != "multipak-smoke-2":
            raise RuntimeError("The AppImage update did not replace the executable")
        engine.cleanup(updated)
        if managed.exists() or shortcut.exists() or list(store.transactions()):
            raise RuntimeError("AppImage removal left managed files or records behind")
        if sentinel.read_text() != "preserve me":
            raise RuntimeError("Removal changed an unrelated file")
    if originals != (first.read_bytes(), second.read_bytes()):
        raise RuntimeError("The lifecycle changed the original AppImages")
    return {
        "appimage_install": True,
        "appimage_execute": True,
        "appimage_update": True,
        "appimage_remove": True,
        "originals_preserved": True,
    }


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]), Path(sys.argv[2]))))
