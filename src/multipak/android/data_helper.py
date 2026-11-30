# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Prepare the private data and exchange directories for an Android instance."""

import os


def prepare_layout(directory, owner):
    private = directory / "private"
    private.mkdir(mode=0o700, exist_ok=True)
    if private.is_symlink() or private.stat().st_uid != 0:
        raise ValueError("The private Android data parent must be root-owned")
    private.chmod(0o700)
    exchange = directory / "exchange"
    exchange.mkdir(mode=0o755, exist_ok=True)
    if exchange.is_symlink() or exchange.stat().st_uid != 0:
        raise ValueError("The Android exchange parent must be root-owned")
    exchange.chmod(0o755)
    for name in ("apks", "icons"):
        path = exchange / name
        path.mkdir(mode=0o755, exist_ok=True)
        if path.is_symlink() or not path.is_dir():
            raise ValueError("Unexpected Android exchange path")
        path.chmod(0o755)
        # Android's system service writes icons as UID 1000. Other host users
        # only need to read them; APK staging belongs to the authenticated user.
        uid, gid = (owner.pw_uid, owner.pw_gid) if name == "apks" else (1000, 1000)
        os.chown(path, uid, gid)
    return private / "data"
