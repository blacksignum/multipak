# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import bz2
import gzip
import io
import lzma
import tarfile

FIELDS = (
    ("metadata/CATEGORY", b"app-editors\n"),
    ("metadata/PF", b"demo-editor-2.4_rc1-r2\n"),
    ("metadata/CHOST", b"x86_64-pc-linux-gnu\n"),
    ("metadata/SLOT", b"0/2.4\n"),
    ("metadata/BUILD_ID", b"7\n"),
    ("metadata/repository", b"gentoo\n"),
    ("metadata/DESCRIPTION", b"A test editor\n"),
    ("metadata/USE", b"gui -wayland\n"),
    ("metadata/RDEPEND", b"sys-libs/zlib\n"),
    ("metadata/PDEPEND", b"app-misc/example\n"),
    ("metadata/IDEPEND", b"dev-util/desktop-file-utils\n"),
    ("metadata/environment.bz2", b"ignored build environment"),
)


def _tar(members):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, contents in members:
            member = tarfile.TarInfo(name)
            if isinstance(contents, str):
                member.type = tarfile.SYMTYPE
                member.linkname = contents
                archive.addfile(member)
            else:
                member.size = len(contents)
                archive.addfile(member, io.BytesIO(contents))
    return buffer.getvalue()


def _compress(data, compression):
    if compression == "zst":
        try:
            from compression import zstd
        except ImportError:
            import zstandard

            return zstandard.ZstdCompressor().compress(data)
        return zstd.compress(data)
    return {"gz": gzip.compress, "bz2": bz2.compress, "xz": lzma.compress}[compression](data)


def make_gpkg(path, *, fields=FIELDS, compression="", marker=True, reverse=False, image=None):
    inner = _tar(fields)
    suffix = f".{compression}" if compression else ""
    if compression:
        inner = _compress(inner, compression)
    if image is None:
        image = _tar((("image/usr/bin/demo", b"#!/bin/sh\nexit 77\n"),))
    members = [
        ("gpkg-1", b""),
        (f"metadata.tar{suffix}", inner),
        ("image.tar", image),
        ("Manifest", b"test manifest\n"),
    ]
    if not marker:
        members.pop(0)
    if reverse:
        members.reverse()
    path.write_bytes(_tar((f"demo-editor-2.4_rc1-r2-7/{name}", data) for name, data in members))
    return path
