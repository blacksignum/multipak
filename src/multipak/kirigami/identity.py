# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Desktop identity shared by the native installer and manager."""

from pathlib import Path

from PySide6.QtGui import QIcon

from multipak import host
from multipak.localization import tr


def configure_application(app, *, manager=False):
    desktop_id = (
        (host.APP_ID if host.is_flatpak() else "io.github.multipak.manager")
        if manager
        else host.installer_desktop_id()
    )
    role = "manager" if manager else "installer"
    display = tr("Manager") if manager else tr("Installer")
    app.setApplicationName(desktop_id)
    app.setApplicationDisplayName(tr("Application {0} — MultiPak").format(display))
    # In the Flatpak both windows share the sandbox ID, which opens files; the installer's
    # windows still name their own hidden launcher, so the taskbar shows the installer icon.
    window_id = desktop_id if manager or not host.is_flatpak() else f"{host.APP_ID}.installer"
    app.setDesktopFileName(window_id)
    asset = Path(__file__).with_name("assets") / f"multipak-{role}.svg"
    icon_name = f"{host.APP_ID}.{role}" if host.is_flatpak() else f"io.github.multipak.{role}"
    app.setWindowIcon(QIcon.fromTheme(icon_name, QIcon(str(asset))))
