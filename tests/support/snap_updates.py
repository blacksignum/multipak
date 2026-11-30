# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

from types import SimpleNamespace

from multipak.models import Transaction


def installed_snap(store, token, name, revision, *, channel="", runtime=(), status="installed"):
    tx = Transaction(
        token * 32,
        "",
        "",
        name,
        "1.0",
        "snap",
        "",
        method="snap",
        status=status,
        snap_name=name,
        snap_revision=revision,
        snap_channel=channel,
        snap_runtime=list(runtime),
    )
    store.save(tx)
    return tx


def release(revision, channel):
    return SimpleNamespace(revision=revision, version=f"v{revision}", channel=channel)
