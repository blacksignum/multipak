# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Reading what the helper app leaves in Android's data, as root.

Nothing from Android is trusted: folders are opened without following links, and files must
be small, regular and the helper's (its Android user is read from packages.list)."""

import os
import re
import stat

from multipak_input import MAPPER as HELPER
from multipak_instance import current as instance

MAX_LIST = 1024 * 1024
DELAY_MS = 250  # Signals are sent at most this often.
FIRST_APP_UID = 10000  # Android apps run as 10000-19999.
SYSTEM_UIDS = (0, 1000)  # Owners Android gives packages.list.
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC


def _read(directory, name, limit):
    """Read a regular file below an already opened folder, never following a link."""
    descriptor = os.open(name, FILE, dir_fd=directory)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("Not a small regular file")
        data = b""
        while len(data) <= limit:
            part = os.read(descriptor, limit + 1 - len(data))
            if not part:
                break
            data += part
        if len(data) > limit:
            raise ValueError("File too large")
        return data, info
    finally:
        os.close(descriptor)


def _descend(start, names):
    """Open each folder in turn from start; a folder replaced by a link fails."""
    descriptor = start
    try:
        for name in names:
            child = os.open(name, DIRECTORY, dir_fd=descriptor)
            if descriptor != start:
                os.close(descriptor)
            descriptor = child
    except BaseException:
        if descriptor != start:
            os.close(descriptor)
        raise
    return descriptor


def package_uid(data, packages):
    """The Android user of the first listed app found in packages.list, or None;
    never guessed from file owners."""
    system = _descend(data, ("system",))
    try:
        text, info = _read(system, "packages.list", MAX_LIST)
    finally:
        os.close(system)
    if info.st_uid not in SYSTEM_UIDS:
        raise ValueError("packages.list has an unexpected owner")
    found = {}
    for line in text.decode("utf-8", "replace").splitlines():
        fields = line.split()
        if len(fields) > 1 and fields[0] in packages and re.fullmatch(r"[0-9]{1,9}", fields[1]):
            uid = int(fields[1])
            if FIRST_APP_UID <= uid < FIRST_APP_UID + 10000:
                found.setdefault(fields[0], uid)
    return next((found[name] for name in packages if name in found), None)


def helper_uid(data):
    uid = package_uid(data, (HELPER,))
    if uid is None:
        raise ValueError("The MultiPak helper is not installed")
    return uid


def monitor(parts, notify):
    """Watch a folder below Android's data for files renamed or created in."""
    from gi.repository import Gio, GLib

    path = os.path.join(instance().data, *parts)
    watcher = Gio.File.new_for_path(path).monitor_directory(
        Gio.FileMonitorFlags.WATCH_MOVES, None
    )
    pending = []

    def fire():
        pending.clear()
        notify()
        return GLib.SOURCE_REMOVE

    def changed(_monitor, _file, _other, event):
        # The helper renames finished files in; CREATED also covers the folder's first file.
        arrived = (Gio.FileMonitorEvent.CREATED, Gio.FileMonitorEvent.MOVED_IN)
        if event in arrived and not pending:
            pending.append(GLib.timeout_add(DELAY_MS, fire))

    watcher.connect("changed", changed)
    return watcher
