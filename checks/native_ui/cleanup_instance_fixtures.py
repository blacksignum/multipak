# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Remove only the disposable Android environments created by native checks."""

import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "src"))
from multipak.android import instances_helper as helper  # noqa: E402


def main():
    owner = helper.caller()
    source = Path("/var/lib/waydroid/waydroid.cfg")
    original = source.read_bytes() if source.exists() else None
    for identifier in ("mpwtesta", "mpwtestb", "mpwtestc"):
        if not (helper.BASE / "instances" / identifier / "instance.json").is_file():
            continue
        info = helper.metadata(identifier, owner)
        labels = {
            "mpwtesta": "MultiPak - Teste A",
            "mpwtestb": "MultiPak - Teste B",
            "mpwtestc": "MultiPak - Teste Android 11",
        }
        if info["label"] != labels[identifier]:
            raise RuntimeError(f"Refusing to remove a non-fixture instance: {identifier}")
        helper.remove(owner, identifier, True)
        applications = Path(info["home"]) / ".local/share/applications"
        for shortcut in applications.glob(f"multipak-waydroid.{identifier}.*.desktop"):
            shortcut.unlink()
    assert (source.read_bytes() if source.exists() else None) == original
    print("MULTIPAK_TEST_ENVIRONMENTS_CLEANED", flush=True)


if __name__ == "__main__":
    main()
