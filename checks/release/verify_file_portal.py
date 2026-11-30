#!/usr/bin/env python3
# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Check document portal permissions and package inspection in an installed Flatpak."""

import argparse
import io
import json
import subprocess
import tarfile
import tempfile
from pathlib import Path

from verify_flatpak import APP_ID, appimage_fixture

PROBE = """
import json, os, sys, threading
from pathlib import Path
from multipak import host
from multipak.metadata import inspect_package
from multipak.process import Runner
# Flatpak mounts the portal under the sandbox's runtime directory.
path = Path(os.environ["XDG_RUNTIME_DIR"], "doc", sys.argv[1], sys.argv[2])
assert host.installer_desktop_id() == host.APP_ID
expected = sys.argv[3]
if expected == 'denied':
    assert not path.exists(), 'A document granted only to another ID became readable'
    print(json.dumps({'denied': True}))
else:
    package = inspect_package(path, Runner(threading.Event(), lambda _: None))
    assert package.kind == expected, (package.kind, expected)
    print(json.dumps({'kind': package.kind, 'name': package.name, 'version': package.version}))
"""


def command(argv):
    return subprocess.check_output(list(map(str, argv)), text=True, timeout=120).strip()


def deb_fixture(folder):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        data = (
            b"Package: multipak-portal-test\nVersion: 1\nArchitecture: all\nDescription: fixture\n"
        )
        member = tarfile.TarInfo("./control")
        member.size = len(data)
        archive.addfile(member, io.BytesIO(data))

    def ar_member(name, content):
        header = f"{name + '/':<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(content):<10}`\n"
        return header.encode() + content + (b"\n" if len(content) % 2 else b"")

    path = folder / "portal test.deb"
    path.write_bytes(
        b"!<arch>\n"
        + ar_member("debian-binary", b"2.0\n")
        + ar_member("control.tar.gz", buffer.getvalue())
    )
    return path


def verify(app_id):
    documents = []
    bus = [
        "gdbus",
        "call",
        "--session",
        "--dest",
        "org.freedesktop.portal.Documents",
        "--object-path",
        "/org/freedesktop/portal/documents",
        "--method",
    ]
    try:
        with tempfile.TemporaryDirectory(prefix="multipak-portal-check-") as folder:
            folder = Path(folder)
            fixtures = [(deb_fixture(folder), "deb"), (appimage_fixture(folder, "1"), "appimage")]
            results = []
            for path, kind in fixtures:
                for granted_id, expected in ((app_id + ".installer", "denied"), (app_id, kind)):
                    if expected == "denied":
                        shared = command(
                            [
                                "flatpak",
                                "document-export",
                                "--unique",
                                "--transient",
                                "--allow-read",
                                "--app=" + granted_id,
                                path,
                            ]
                        )
                        document = Path(shared).parent.name
                        documents.append(document)
                    else:
                        command(
                            [
                                *bus,
                                "org.freedesktop.portal.Documents.GrantPermissions",
                                document,
                                app_id,
                                "['read']",
                            ]
                        )
                    result = json.loads(
                        command(
                            [
                                "flatpak",
                                "run",
                                "--user",
                                "--command=python3",
                                app_id,
                                "-c",
                                PROBE,
                                document,
                                path.name,
                                expected,
                            ]
                        )
                    )
                    results.append(dict(granted_id=granted_id, expected=expected, result=result))
            return results
    finally:
        for document in documents:
            command([*bus, "org.freedesktop.portal.Documents.Delete", document])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-id", default=APP_ID)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.unlink(missing_ok=True)
    results = verify(args.app_id)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n")
    print("Document portal: denied wrong ID and inspected DEB/AppImage with the correct ID.")


if __name__ == "__main__":
    main()
