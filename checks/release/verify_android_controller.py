#!/usr/bin/env python3
# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Verify that an APK is signed and was built from the current controller sources."""

import argparse
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from build_android_controller import source_digest  # noqa: E402


def verify(apk, source, build_tools, java_home):
    environment = dict(os.environ, JAVA_HOME=str(java_home))
    environment["PATH"] = str(java_home / "bin") + os.pathsep + environment["PATH"]
    subprocess.run(
        [str(build_tools / "apksigner"), "verify", str(apk)],
        env=environment,
        check=True,
        capture_output=True,
    )
    badging = subprocess.check_output(
        [str(build_tools / "aapt2"), "dump", "badging", str(apk)],
        text=True,
    )
    package = re.search(
        r"package: name='([^']+)' versionCode='([^']+)' versionName='([^']+)'", badging
    )
    manifest = ET.parse(source / "AndroidManifest.xml").getroot()
    android = "{http://schemas.android.com/apk/res/android}"
    expected = (
        manifest.attrib["package"],
        manifest.attrib[android + "versionCode"],
        manifest.attrib[android + "versionName"],
    )
    if package is None or package.groups() != expected:
        raise ValueError("APK identity or version differs from AndroidManifest.xml")
    with zipfile.ZipFile(apk) as archive:
        digest = archive.read("assets/multipak-source.sha256").decode().strip()
        if digest != source_digest(source):
            raise ValueError("Controller sources changed after this APK was built")
        if not archive.read("classes.dex").startswith(b"dex\n"):
            raise ValueError("The controller APK has no executable DEX payload")
    return {"package": expected[0], "version": expected[2], "source_sha256": digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apk", type=Path, default=ROOT / "third_party/waydroid/assets/multipak-controller.apk"
    )
    parser.add_argument("--build-tools", required=True, type=Path)
    parser.add_argument("--java-home", required=True, type=Path)
    args = parser.parse_args()
    print(verify(args.apk, ROOT / "android/controller", args.build_tools, args.java_home))


if __name__ == "__main__":
    main()
