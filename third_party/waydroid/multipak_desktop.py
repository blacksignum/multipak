# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Keep Android in step with the desktop and report which integrations are active."""

import importlib.metadata
import importlib.util
import json
import logging
import os
import re
from pathlib import Path

from multipak_instance import current as instance

LOCALE = "persist.sys.locale"
TIMEZONE = "persist.sys.timezone"
# The desktop's light or dark choice, read through the desktop portal (KDE and GNOME).
PORTAL = ("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop")
SETTINGS = "org.freedesktop.portal.Settings"
APPEARANCE, COLOR_SCHEME = "org.freedesktop.appearance", "color-scheme"
# Only LineageOS 20 images forward notifications to the desktop.
NOTIFYING_RELEASES = ("20.0",)


def desktop_locale(environ=os.environ):
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = environ.get(name, "")
        if value:
            break
    match = re.fullmatch(r"([a-z]{2,3})(?:_([A-Z]{2}))?(?:\.[^@]*)?(?:@.*)?", value)
    if not match:
        return None
    return "-".join(part for part in match.groups() if part)


def desktop_timezone(localtime="/etc/localtime", environ=os.environ):
    value = environ.get("TZ", "").removeprefix(":")
    if not value:
        target = os.path.realpath(localtime)
        value = target.partition("/zoneinfo/")[2] if "/zoneinfo/" in target else ""
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9_+-]+){0,2}", value):
        return value
    return None


def dark_from(value):
    """The portal's color-scheme: 1 is dark, 2 is light, 0 (no preference) leaves Android alone."""
    while isinstance(value, (list, tuple)) and len(value) == 1:
        value = value[0]  # Older portals wrap the value once more (Read instead of ReadOne).
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return {1: True, 2: False}.get(number)


def desktop_dark(bus):
    """True for a dark desktop, False for a light one, None when the desktop does not say."""
    import dbus

    settings = dbus.Interface(bus.get_object(*PORTAL), SETTINGS)
    try:
        value = settings.ReadOne(APPEARANCE, COLOR_SCHEME)
    except dbus.DBusException:
        try:
            value = settings.Read(APPEARANCE, COLOR_SCHEME)
        except dbus.DBusException:
            return None
    return dark_from(value)


def apply_theme(manager, dark):
    if dark is not None:
        manager.NightMode(bool(dark))
        logging.info("Android follows the desktop's %s theme", "dark" if dark else "light")


def sync(platform, manager=None, bus=None):
    """Copy the desktop language and time zone to Android (they apply on the next start)
    and its light or dark theme (applied at once)."""
    changed = []
    for prop, value in ((LOCALE, desktop_locale()), (TIMEZONE, desktop_timezone())):
        if value and platform.getprop(prop, "") != value:
            platform.setprop(prop, value)
            changed.append(prop)
    if changed:
        logging.info("Android will follow the desktop %s from its next start", ", ".join(changed))
    if manager is not None:
        try:
            import dbus

            apply_theme(manager, desktop_dark(bus or dbus.SessionBus()))
        except Exception as error:
            logging.warning("Android will keep its own light or dark theme: %s", error)
    return changed


def follow_theme(manager_factory, bus=None):
    """In the user's session: switch Android when the desktop switches between light and dark."""
    import dbus

    def changed(namespace, key, value):
        if namespace == APPEARANCE and key == COLOR_SCHEME:
            try:
                apply_theme(manager_factory(), dark_from(value))
            except Exception as error:
                logging.warning("Android will keep its own light or dark theme: %s", error)

    (bus or dbus.SessionBus()).add_signal_receiver(
        changed, signal_name="SettingChanged", dbus_interface=SETTINGS, path=PORTAL[1]
    )


def _gbinder_version():
    try:
        return importlib.metadata.version("gbinder-python")
    except importlib.metadata.PackageNotFoundError:
        return None


def _version_at_least(value, minimum):
    try:
        return tuple(int(p) for p in value.split(".")[:2]) >= minimum
    except (AttributeError, ValueError):
        return False


def diagnose(session_bus=None, platform=None):
    gbinder = _gbinder_version()
    result = {
        "instance": instance().id,
        "release": instance().release,
        "notifications_image": instance().release in NOTIFYING_RELEASES,
        "notifications_server": bool(session_bus and session_bus.name_has_owner("org.freedesktop.Notifications")),
        "gbinder": gbinder,
        "gbinder_images_safe": _version_at_least(gbinder, (1, 3)),
        "clipboard_text": True,
        "clipboard_pyclip": importlib.util.find_spec("pyclip") is not None,
        "running": platform is not None,
        "desktop_locale": desktop_locale(),
        "desktop_timezone": desktop_timezone(),
    }
    if platform is not None:
        result["android_locale"] = platform.getprop(LOCALE, "")
        result["android_timezone"] = platform.getprop(TIMEZONE, "")
    return result


def run(args):
    import dbus
    import tools.helpers.ipc
    from tools.interfaces import IPlatform

    try:
        bus = dbus.SessionBus()
    except dbus.DBusException:
        bus = None
    platform = None
    try:
        tools.helpers.ipc.DBusSessionService()
        if tools.helpers.ipc.DBusContainerService().GetSession().get("state") == "RUNNING":
            platform = IPlatform.get_service(args)
    except dbus.DBusException:
        pass
    print(json.dumps(diagnose(bus, platform)))
