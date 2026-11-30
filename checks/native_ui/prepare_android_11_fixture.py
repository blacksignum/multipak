# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Prepare one disposable Android 11 environment from verified official archives."""

import configparser
import hashlib
import io
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

from arguments import arguments

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "src"))
from multipak.android import instances_helper as helper  # noqa: E402


def main():
    args = arguments(reference=True)
    owner = helper.caller()
    identifier = "mpwtestc"
    if (helper.BASE / "instances" / identifier).exists():
        if helper.metadata(identifier, owner)["label"] != "MultiPak - Teste Android 11":
            raise RuntimeError(f"Refusing to overwrite a non-fixture instance: {identifier}")
    helper.deploy(PROJECT / "src/multipak/assets/waydroid-runtime.tar.gz")
    helper.allocate(owner, identifier, "MultiPak - Teste Android 11", "android-11")
    directory = helper.BASE / "instances" / identifier
    images = directory / "images"
    images.mkdir(exist_ok=True)
    values = {}
    for channel, filename in (
        ("android-system-channel.json", "system.img"),
        ("android-vendor-channel.json", "vendor.img"),
    ):
        data = json.loads((args.reference / channel).read_text())
        record = max(
            (r for r in data["response"] if r["version"] == "18.1"), key=lambda r: r["datetime"]
        )
        archive = args.reference / "android11-images" / record["filename"]
        with archive.open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == record["id"]
        with zipfile.ZipFile(archive) as payload:
            payload.extract(filename, images)
        prefix = "system" if filename == "system.img" else "vendor"
        values[prefix + "_ota"] = (
            "https://ota.waydro.id/system/lineage/waydroid_x86_64/VANILLA.json"
            if prefix == "system"
            else "https://ota.waydro.id/vendor/waydroid_x86_64/MAINLINE.json"
        )
        values[prefix + "_datetime"] = str(record["datetime"])
    cfg = configparser.ConfigParser()
    cfg["waydroid"] = values
    cfg["properties"] = {"persist.waydroid.multi_windows": "false"}
    text = io.StringIO()
    cfg.write(text)
    helper.atomic(directory / "waydroid.cfg", text.getvalue().encode())
    with tempfile.TemporaryDirectory(prefix="multipak-11-watch-") as temp:
        watch = Path(temp) / "running"
        watch.touch(mode=0o600)
        os.chown(watch, owner.pw_uid, owner.pw_gid)
        os.chown(temp, owner.pw_uid, owner.pw_gid)
        assert helper.initialize(identifier, str(watch)) == 0
    helper.run(["/usr/bin/systemctl", "enable", "--now", f"multipak-waydroid@{identifier}.service"])
    print("MULTIPAK_ANDROID_11_FIXTURE_READY", flush=True)


if __name__ == "__main__":
    main()
