#!/usr/bin/env python3
# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Check the installed Flatpak's packaged backend and actual Qt windows in a disposable VM."""

import argparse
import json
import os
import platform
import struct
import subprocess
import tempfile
from pathlib import Path

APP_ID = "io.github.blacksignum.multipak"

# This code runs with the Flatpak's Python, libraries, permissions and filesystem.
INSPECT = """
import io, json, tempfile, tarfile
from pathlib import Path
from multipak.metadata import inspect_package
from multipak import __version__
def member(name, data):
    header = f"{name + '/':<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\\n".encode()
    return header + data + (b"\\n" if len(data) % 2 else b"")
with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "package with spaces.deb"
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:gz") as archive:
        data = b"Package: multipak-smoke\\nVersion: 1\\nArchitecture: all\\nDescription: smoke\\n"
        info = tarfile.TarInfo("./control"); info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    path.write_bytes(
        b"!<arch>\\n" + member("debian-binary", b"2.0\\n")
        + member("control.tar.gz", payload.getvalue())
    )
    package = inspect_package(path, None)
    assert (package.kind, package.name, package.version) == ("deb", "multipak-smoke", "1")
from multipak import host
import configparser
identity = configparser.ConfigParser(interpolation=None)
identity.read('/.flatpak-info')
actual_id = identity['Application']['name']
assert host.APP_ID == actual_id
assert host.installer_desktop_id() == actual_id, 'File handler and portal identities differ'
desktop = configparser.ConfigParser(interpolation=None)
desktop.read('/app/share/applications/' + actual_id + '.desktop')
entry = desktop['Desktop Entry']
assert entry['Exec'] == 'multipak-open %u'
assert 'application/vnd.appimage;' in entry['MimeType']
assert 'application/vnd.debian.binary-package;' in entry['MimeType']
window = configparser.ConfigParser(interpolation=None)
window.read('/app/share/applications/' + actual_id + '.installer.desktop')
assert window['Desktop Entry']['NoDisplay'] == 'true' and 'MimeType' not in window['Desktop Entry']
print(json.dumps({"version": __version__, "app_id": host.APP_ID,
                  "deb_inspection": True, "file_activation_identity": True}))
"""

VERIFY_IMAGE = """
import json, sys
from PySide6.QtGui import QImage
image = QImage(sys.argv[1])
assert not image.isNull() and image.width() > 0 and image.height() > 0, sys.argv[1]
print(json.dumps({'width': image.width(), 'height': image.height()}))
"""


def appimage_fixture(directory, version):
    source = directory / ("appdir-" + version)
    source.mkdir()
    (source / "smoke.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=MultiPak Smoke\nExec=AppRun\n"
        f"X-AppImage-Version={version}\n"
    )
    (source / "AppRun").write_text(f"#!/bin/sh\nprintf 'multipak-smoke-{version}\\n'\n")
    (source / "AppRun").chmod(0o755)
    payload = directory / (version + ".squashfs")
    run(
        [
            "mksquashfs",
            str(source),
            str(payload),
            "-noappend",
            "-comp",
            "gzip",
            "-processors",
            "1",
            "-mem",
            "64M",
        ]
    )
    header = bytearray(4096)
    header[:16] = b"\x7fELF\x02\x01\x01\x00AI\x02\x00\x00\x00\x00\x00"
    struct.pack_into("<H", header, 18, 183 if platform.machine() == "aarch64" else 62)
    struct.pack_into("<Q", header, 40, 512)
    struct.pack_into("<HH", header, 58, 64, 1)
    target = directory / (version + ".AppImage")
    target.write_bytes(header + payload.read_bytes())
    return target


def run(command, *, environment=None):
    return subprocess.run(
        command, check=True, text=True, capture_output=True, env=environment, timeout=90
    ).stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-id", default=APP_ID)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument(
        "--output", type=Path, required=True, help="Artifact directory under your home"
    )
    args = parser.parse_args()
    output = args.output.expanduser().resolve()
    if not output.is_relative_to(Path.home().resolve()):
        parser.error("Use an output directory under your home so it is visible inside the Flatpak")
    output.mkdir(parents=True, exist_ok=True)
    # Clear only the final verdict; stale screenshots cannot count as this run's evidence.
    report = output / "flatpak-smoke.json"
    report.unlink(missing_ok=True)
    run(["flatpak", "info", "--user", args.app_id])
    result = json.loads(
        run(
            [
                "flatpak",
                "run",
                "--user",
                "--no-documents-portal",
                "--command=python3",
                args.app_id,
                "-c",
                INSPECT,
            ]
        )
    )
    if result.get("version") != args.expected_version or result.get("app_id") != args.app_id:
        raise RuntimeError("The installed Flatpak does not match the expected release and app ID")
    with tempfile.TemporaryDirectory(prefix="appimage-fixtures-", dir=output) as directory:
        first, second = (appimage_fixture(Path(directory), version) for version in ("1", "2"))
        lifecycle = Path(__file__).with_name("flatpak_lifecycle.py").read_text()
        result.update(
            json.loads(
                run(
                    [
                        "flatpak",
                        "run",
                        "--user",
                        "--no-documents-portal",
                        "--command=python3",
                        args.app_id,
                        "-c",
                        lifecycle,
                        str(first),
                        str(second),
                    ]
                )
            )
        )
    for name, command, options in [
        ("manager", "multipak-manager", ["--preview"]),
        ("installer", "multipak-installer", ["--page", "environment"]),
    ]:
        screenshot = output / (name + ".png")
        screenshot.unlink(missing_ok=True)
        run(
            [
                "flatpak",
                "run",
                "--user",
                "--no-documents-portal",
                "--env=QT_QPA_PLATFORM=offscreen",
                "--env=QT_QUICK_BACKEND=software",
                f"--command={command}",
                args.app_id,
                *options,
                "--screenshot",
                str(screenshot),
            ],
            environment=os.environ.copy(),
        )
        if not screenshot.is_file() or screenshot.stat().st_size < 100:
            raise RuntimeError(f"The {name} window did not produce its screenshot")
        json.loads(
            run(
                [
                    "flatpak",
                    "run",
                    "--user",
                    "--no-documents-portal",
                    "--command=python3",
                    args.app_id,
                    "-c",
                    VERIFY_IMAGE,
                    str(screenshot),
                ]
            )
        )
        result[name + "_window"] = True
    report.write_text(json.dumps(result, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    main()
