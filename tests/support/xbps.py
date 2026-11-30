# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import io
import plistlib
import tarfile
from pathlib import Path


def write_xbps(path: Path, mode: str, **overrides) -> Path:
    props = {
        "pkgname": "demo-app",
        "pkgver": "demo-app-1.2.3_4",
        "architecture": "noarch",
        "run_depends": ["glibc>=2.36_1"],
        "shlib-requires": ["libc.so.6"],
        "short_desc": "Demo application",
    }
    with tarfile.open(path, mode) as archive:
        for name, data in (
            ("./INSTALL", b"exit 999\n"),
            ("./props.plist", plistlib.dumps(props | overrides)),
            ("./files.plist", plistlib.dumps({})),
        ):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    return path
