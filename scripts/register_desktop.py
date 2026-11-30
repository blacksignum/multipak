# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Register the native launchers, icons and MIME definitions.

Run by install_local.py with the newly installed environment's Python."""

import shutil
import sys
from pathlib import Path

from multipak.integration.desktop import quote_exec
from multipak.integration.native_launchers import migrate_native_launchers


def main() -> None:
    command, data, project = map(Path, sys.argv[1:])
    data = data.resolve()
    multipak_command = command.with_name("multipak-installer")
    desktop = data / "applications/io.github.multipak.installer.desktop"
    desktop.parent.mkdir(parents=True, exist_ok=True)
    text = (project / "data/io.github.multipak.installer.desktop").read_text()
    text = text.replace(
        "Exec=multipak-installer %u", f"Exec={quote_exec(str(multipak_command))} %u"
    )
    icons = {}
    for role in ("installer", "manager"):
        multipak_icon = data / f"icons/hicolor/scalable/apps/io.github.multipak.{role}.svg"
        multipak_icon.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(
            project / f"src/multipak/kirigami/assets/multipak-{role}.svg", multipak_icon
        )
        launcher_icon = data / f"icons/hicolor/256x256/apps/io.github.multipak.{role}.png"
        launcher_icon.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(
            project / f"src/multipak/kirigami/assets/multipak-{role}.png", launcher_icon
        )
        icons[role] = launcher_icon
    # Local launchers use the installed file, independent of the icon theme cache.
    text = text.replace("Icon=io.github.multipak.installer", f"Icon={icons['installer']}")
    desktop.write_text(text)
    mime_dir = data / "mime/packages"
    mime_dir.mkdir(parents=True, exist_ok=True)
    for source_name, target_name in (
        ("multipak-packages.xml", "io.github.multipak.packages.xml"),
        ("multipak-android.xml", "io.github.multipak.android.xml"),
        ("multipak-snap.xml", "io.github.multipak.snap.xml"),
    ):
        shutil.copyfile(project / "src/multipak/assets" / source_name, mime_dir / target_name)
    manager = (project / "data/io.github.multipak.manager.desktop").read_text()
    manager_command = command.with_name("multipak-manager")
    manager = manager.replace("Exec=multipak-manager", f"Exec={quote_exec(str(manager_command))}")
    manager = manager.replace("Icon=io.github.multipak.manager", f"Icon={icons['manager']}")
    (desktop.parent / "io.github.multipak.manager.desktop").write_text(manager)
    migrate_native_launchers(data, command.parent)


if __name__ == "__main__":
    main()
