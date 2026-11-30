# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Input preferences confined to the explicitly selected MultiPak instance."""

import fcntl
import fnmatch
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from multipak_instance import current as instance

TOUCH = "persist.waydroid.fake_touch"
KEYBOARD = "show_ime_with_hard_keyboard"
SECURE = 0  # id.waydro.waydroid.Platform.SETTINGS_SECURE
GLOBAL = 2
POLICY = "policy_control"
ARROWS = "multipak_arrow_packages"
# The MultiPak Android Controller app: arrow gestures and sharing files with Linux.
MAPPER = "io.github.blacksignum.multipak.controller"
SERVICE = MAPPER + "/.ArrowService"
ARROW_SERVICES = {SERVICE, MAPPER + "/" + MAPPER + ".ArrowService"}
APK_DIGEST = "controller_apk_sha256"
ACCESSIBILITY = "enabled_accessibility_services"


def ensure_mapper(platform, manager):
    """Install or update the controller app and report whether it changed."""
    source = Path(__file__).parent / "assets/multipak-controller.apk"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    with preferences() as path:
        values = load_preferences(path)
        if MAPPER in manager.ListPackages() and values.get(APK_DIGEST) == digest:
            return False
        shared = instance().exchange / "apks"
        shared.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="multipak-controller-", dir=shared) as directory:
            os.chmod(directory, 0o755)
            target = Path(directory) / "controller.apk"
            shutil.copyfile(source, target)
            result = platform.installApp(f"/data/waydroid_tmp/{target.parent.name}/{target.name}")
            if result != 0 or not _controller_listed(manager):
                raise RuntimeError("Could not install the MultiPak Android Controller.")
        values[APK_DIGEST] = digest
        save_preferences(path, values)
    return True


def _controller_listed(manager):
    """Wait up to ten seconds for Android to list the installed controller."""
    for attempt in range(20):
        if MAPPER in manager.ListPackages():
            return True
        if attempt < 19:
            time.sleep(0.5)
    return False


def set_arrows(platform, package, enabled):
    validate_package(package)
    packages = set(filter(None, (platform.settingsGetString(SECURE, ARROWS) or "").split(",")))
    packages.discard(package)
    if enabled:
        packages.add(package)
    services = list(filter(None, (platform.settingsGetString(SECURE, ACCESSIBILITY) or "").split(":")))
    # Preserve other accessibility services and every other application's profile.
    services = [s for s in services if s not in ARROW_SERVICES]
    if packages:
        services.append(SERVICE)
    values = {ARROWS: ",".join(sorted(packages)), ACCESSIBILITY: ":".join(services)}
    if packages:
        values["accessibility_enabled"] = "1"
    # Package-added processing can reset accessibility immediately after the
    # first install. Require stable readback while Android registers the service.
    stable = 0
    for _ in range(12):
        for key, value in values.items():
            if platform.settingsGetString(SECURE, key) != value:
                platform.settingsPutString(SECURE, key, value)
                stable = 0
        time.sleep(0.2)
        if all(platform.settingsGetString(SECURE, key) == value for key, value in values.items()):
            stable += 1
            if stable >= 2:
                return
        else:
            stable = 0
    raise RuntimeError("Android did not confirm the arrow gesture preference.")


def ensure_helper(platform, manager):
    """Install or update the helper app when Android is ready."""
    ensure_mapper(platform, manager)


def validate_package(package):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+", package):
        raise ValueError("Invalid Android package ID")


@contextmanager
def preferences():
    directory = instance().user_state
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "input-preferences.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield directory / "input-preferences.json"


def load_preferences(path):
    if not path.exists():
        return {}
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError("Invalid Android input preferences")
    return value


def save_preferences(path, values):
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            json.dump(values, output)
            output.flush()
            os.fsync(output.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def keyboard_wanted():
    """The owner's choice from the container's menu; off until chosen."""
    with preferences() as path:
        return load_preferences(path).get("keyboard") is True


def apply_keyboard(platform):
    # Each app launch: the container's menu decides, not a change made inside Android.
    set_keyboard(platform, keyboard_wanted())


def media_volume_max(output):
    # "volume is 4 in range [0..15]" (Android 13 --get) or
    # "invalid volume index 999 for stream 3 (should be in [0..15])" (refused --set).
    match = re.search(r"\[\d+\.\.(\d+)\]", output)
    return int(match.group(1)) if match else None


def initialize_volume(manager):
    # Android's media volume starts at its maximum, so the Linux mixer alone sets loudness.
    # Once per container, like the keyboard: later changes made inside Android remain
    # respected.
    with preferences() as path:
        values = load_preferences(path)
        if values.get("media_volume_max"):
            return False
        manager.MediaVolumeMax()
        values["media_volume_max"] = True
        save_preferences(path, values)
    return True


def launch_policy(platform, multiwin):
    value = "immersive.status=*" if multiwin == "false" else "immersive.full=*"
    platform.settingsPutString(GLOBAL, POLICY, value)


def set_keyboard(platform, enabled):
    value = "1" if enabled else "0"
    platform.settingsPutString(SECURE, KEYBOARD, value)
    if platform.settingsGetString(SECURE, KEYBOARD) != value:
        raise RuntimeError("Android did not confirm the keyboard preference.")


def touch_value(previous, package, enabled):
    validate_package(package)
    entries = [item for item in previous.split(",") if item]
    inherited = any(item != package and fnmatch.fnmatchcase(package, item) for item in entries)
    if not enabled and inherited:
        raise ValueError("A shared mouse-as-touch rule already includes this application.")
    entries = [item for item in entries if item != package]
    if enabled and not inherited:
        entries.append(package)
    value = ",".join(entries)
    if len(value.encode()) > 91:
        raise ValueError("The mouse-as-touch application list has reached Android's limit.")
    return value


def read(platform, package):
    validate_package(package)
    value = platform.getprop(TOUCH, "")
    if value is None:
        raise RuntimeError("Android did not return its input preferences.")
    return {
        "touch": any(fnmatch.fnmatchcase(package, item) for item in value.split(",") if item),
        "arrows": (
            package in (platform.settingsGetString(SECURE, ARROWS) or "").split(",")
            and any(s in ARROW_SERVICES for s in
                    (platform.settingsGetString(SECURE, ACCESSIBILITY) or "").split(":"))
            and platform.settingsGetString(SECURE, "accessibility_enabled") == "1"
        ),
    }


def apply(platform, package, touch, arrows=None):
    validate_package(package)
    with preferences():
        previous = platform.getprop(TOUCH, "")
        if previous is None:
            raise RuntimeError("Android did not return its input preferences.")
        updated = touch_value(previous, package, touch)
        platform.setprop(TOUCH, updated)
        if platform.getprop(TOUCH, "") != updated:
            raise RuntimeError("Android did not confirm the mouse preference.")
        if arrows is not None:
            set_arrows(platform, package, arrows)
    return {**read(platform, package), "touch_changed": previous != updated}


def companion(package):
    validate_package(package)
    if os.getuid() != instance().owner or os.environ.get("MULTIPAK_NO_ANDROID_SETTINGS"):
        return
    command = Path(instance().home) / ".local/share/multipak-runtime/bin/multipak-android-settings"
    if command.is_file():
        subprocess.Popen(
            [str(command), "--instance", instance().id, "--package", package],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )


def run(args):
    import tools.helpers.ipc
    from tools.interfaces import IPlatform

    validate_package(args.PACKAGE)
    tools.helpers.ipc.DBusSessionService()
    manager = tools.helpers.ipc.DBusContainerService()
    frozen = manager.GetSession().get("state") == "FROZEN"
    manager.Unfreeze()
    try:
        platform = IPlatform.get_service(args)
        if not platform:
            raise RuntimeError("Android is not ready. Open the application and try again.")
        if args.mode == "get":
            result = read(platform, args.PACKAGE)
        else:
            arrows = None if args.arrows is None else args.arrows == "on"
            if arrows:
                ensure_mapper(platform, manager)
            result = apply(platform, args.PACKAGE, args.touch == "on", arrows)
    finally:
        if frozen:
            manager.Freeze()
    print(json.dumps(result))


def keyboard_run(args):
    """keyboard get | on | off: the container's virtual keyboard, saved for the next app
    launch and applied at once when Android is running. Prints {"keyboard": ...}."""
    import tools.helpers.ipc
    from tools.interfaces import IPlatform

    if args.mode != "get":
        with preferences() as path:
            values = load_preferences(path)
            values["keyboard"] = args.mode == "on"
            save_preferences(path, values)
        try:
            manager = tools.helpers.ipc.DBusContainerService()
            state = manager.GetSession().get("state")
            if state in ("RUNNING", "FROZEN"):
                manager.Unfreeze()
                try:
                    platform = IPlatform.get_service(args)
                    if platform:
                        apply_keyboard(platform)
                finally:
                    if state == "FROZEN":
                        manager.Freeze()
        except Exception as error:
            # Saved all the same: the next app launch applies it.
            logging.warning("The keyboard will change when an app opens: %s", error)
    print(json.dumps({"keyboard": keyboard_wanted()}))
