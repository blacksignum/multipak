# Copyright 2021 Erfan Abdi
# SPDX-License-Identifier: GPL-3.0-or-later

# Our modifications for MultiPak (marked "MultiPak") are Copyright © 2026
# Goulielmos (for the MultiPak Project) and distributed under GPL-3.0-only.
# MultiPak: the selected named instance.
from multipak_instance import current as instance
import logging
import threading
import tools.config
import tools.helpers.net
# MultiPak: used to list the installed packages.
import tools.helpers.ipc
from pathlib import Path
from contextlib import suppress
from tools.interfaces import IUserMonitor
from tools.interfaces import IPlatform
from gi.repository import GLib

stopping = False


def start(args, session, unlocked_cb=None):

    apps_dir = Path(session["xdg_data_home"]) / "applications"
    apps_dir.mkdir(0o700, exist_ok=True)

    waydroid_user_state_dir = Path(session["waydroid_user_state"])
    # MultiPak: icons come from the instance's exchange folder.
    waydroid_data_icons_dir = instance().exchange / "icons"

    system_apps = [
        "com.android.calculator2",
        "com.android.camera2",
        "com.android.contacts",
        "com.android.deskclock",
        "com.android.documentsui",
        "com.android.email",
        "com.android.gallery3d",
        "com.android.inputmethod.latin",
        "com.android.settings",
        "com.google.android.gms",
        "org.lineageos.aperture",
        "org.lineageos.eleven",
        "org.lineageos.etar",
        "org.lineageos.jelly",
        "org.lineageos.recorder"
    ]

    def prepend_list(old_list, new_list):
        for s in reversed(new_list):
            if s not in old_list:
                old_list.insert(0, s)

    def glib_key_file_get_string_list(key_file, group, key):
        try:
            return key_file.get_string_list(group, key)
        except GLib.GError:
            return []

    def glib_key_file_prepend_string_list(key_file, group, key, new_list):
        lst = glib_key_file_get_string_list(key_file, group, key)
        prepend_list(lst, new_list)
        key_file.set_string_list(group, key, lst)

    def glib_key_file_has_value(key_file, group, key):
        try:
            key_file.get_value(group, key)
            return True
        except GLib.GError:
            return False

    # Migrate waydroid user configs after upgrade
    def user_migration():
        # MultiPak: Waydroid's shortcut migration does not apply.
        pass

    # Creates, deletes, or updates desktop file
    def updateDesktopFile(appInfo):
        if appInfo is None:
            return

        packageName = appInfo["packageName"]
        # MultiPak: shortcut names include the instance.
        desktop_file_path = apps_dir / instance().desktop_name(packageName)

        showApp = False
        for cat in appInfo["categories"]:
            if cat.strip() == "android.intent.category.LAUNCHER":
                showApp = True
                break

        if not showApp:
            # Remove the desktop file if it exists and do not create a new one.
            desktop_file_path.unlink(missing_ok=True)
            return

        desktop_file = GLib.KeyFile()
        with suppress(GLib.GError):
            flags = GLib.KeyFileFlags.KEEP_COMMENTS | GLib.KeyFileFlags.KEEP_TRANSLATIONS
            desktop_file.load_from_file(str(desktop_file_path), flags)

        desktop_file.set_string("Desktop Entry", "Type", "Application")
        # MultiPak: shortcuts name and launch the instance.
        desktop_file.set_string("Desktop Entry", "Name", appInfo["name"] + " (" + instance().label + ")")
        desktop_file.set_string("Desktop Entry", "Exec", instance().command("app", "launch", packageName))
        desktop_file.set_string("Desktop Entry", "Icon", str(waydroid_data_icons_dir / f"{packageName}.png"))
        # MultiPak: The hwcomposer names each window "waydroid.<package>"; match it to this shortcut.
        desktop_file.set_string("Desktop Entry", "StartupWMClass", "waydroid." + packageName)
        glib_key_file_prepend_string_list(desktop_file, "Desktop Entry", "Categories", ["X-WayDroid-App"])
        desktop_file.set_string_list("Desktop Entry", "X-Purism-FormFactor", ["Workstation", "Mobile"])
        glib_key_file_prepend_string_list(desktop_file, "Desktop Entry", "Actions", ["app-settings"])
        if packageName in system_apps and not glib_key_file_has_value(desktop_file, "Desktop Entry", "NoDisplay"):
            desktop_file.set_boolean("Desktop Entry", "NoDisplay", True)

        desktop_file.set_string("Desktop Action app-settings", "Name", "App Settings")
        # MultiPak: App Settings opens in the instance.
        desktop_file.set_string("Desktop Action app-settings", "Exec", instance().command("app", "intent", "android.settings.APPLICATION_DETAILS_SETTINGS", "package:" + packageName))
        desktop_file.set_string("Desktop Action app-settings", "Icon", str(waydroid_data_icons_dir / "com.android.settings.png"))

        desktop_file.save_to_file(str(desktop_file_path))

    def install_controller(platformService):
        if not stopping:
            import multipak_input
            try:
                multipak_input.ensure_helper(platformService, tools.helpers.ipc.DBusContainerService())
            except Exception as error:
                logging.warning("Could not install the MultiPak Android Controller: %s", error)
        return GLib.SOURCE_REMOVE

    def userUnlocked(uid):
        cfg = tools.config.load(args)
        logging.info("Android with user {} is ready".format(uid))

        user_migration()

        if cfg["waydroid"]["auto_adb"] == "True":
            with suppress(RuntimeError):
                tools.helpers.net.adb_connect(args)

        platformService = IPlatform.get_service(args)
        if platformService:
            import multipak_desktop
            try:
                multipak_desktop.sync(platformService, tools.helpers.ipc.DBusContainerService())
            except Exception as error:
                logging.warning("Could not follow the desktop language and time zone: %s", error)
            import multipak_input
            # On Android 11 the package install can wait for the unlock transaction
            # to return. Schedule it after the Binder handler has sent its reply.
            GLib.idle_add(install_controller, platformService)
            try:
                multipak_input.initialize_volume(tools.helpers.ipc.DBusContainerService())
            except Exception as error:
                logging.warning("Could not set the Android media volume: %s", error)
            installed = set(tools.helpers.ipc.DBusContainerService().ListPackages())
            appsList = [a for a in platformService.getAppsInfo() if a["packageName"] in installed]
            for app in appsList:
                updateDesktopFile(app)
            # MultiPak: remove only this instance's stale shortcuts.
            keep = {instance().desktop_name(app["packageName"]) for app in appsList}
            for existing in apps_dir.glob(instance().desktop_glob):
                if existing.name not in keep:
                    existing.unlink()
        if unlocked_cb:
            unlocked_cb()

    def packageStateChanged(mode, packageName, uid):
        platformService = IPlatform.get_service(args)
        if platformService:
            # MultiPak: shortcuts follow the instance's installed packages.
            desktop_file_path = apps_dir / instance().desktop_name(packageName)
            installed = set(tools.helpers.ipc.DBusContainerService().ListPackages())
            if mode == IUserMonitor.PACKAGE_REMOVED or packageName not in installed:
                desktop_file_path.unlink(missing_ok=True)
            else:
                appInfo = platformService.getAppInfo(packageName)
                updateDesktopFile(appInfo)

    def service_thread():
        while not stopping:
            IUserMonitor.add_service(args, userUnlocked, packageStateChanged)

    global stopping
    stopping = False
    args.user_manager = threading.Thread(target=service_thread)
    args.user_manager.start()


def stop(args):
    global stopping
    stopping = True
    try:
        if args.userMonitorLoop:
            args.userMonitorLoop.quit()
    except AttributeError:
        logging.debug("UserMonitor service is not even started")
