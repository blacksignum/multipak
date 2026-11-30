# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import gzip
import lzma
import stat

RECEIPT = b"""\
# SliTaz package receipt v2.
PACKED_SIZE="16K"
PACKAGE='demo-editor'
VERSION=2.4
EXTRAVERSION="-2"
SHORT_DESC="A \\"test\\" editor." # summary
DEPENDS="glibc
ncursesw"

post_install()
{
    PACKAGE=wrong-name
    exit 77
}
"""


def _cpio(members, *, magic=b"070701", corrupt_checksum=False):
    archive = bytearray()
    trailer = ("TRAILER!!!", b"", 0)
    for inode, (name, data, mode) in enumerate([*members, trailer], start=1):
        name = name.encode() + b"\0"
        checksum = sum(data) if magic == b"070702" else 0
        if corrupt_checksum and name == b"./receipt\0":
            checksum += 1
        fields = (inode, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), checksum)
        archive.extend(magic + "".join(f"{field:08x}" for field in fields).encode() + name)
        archive.extend(b"\0" * (-len(archive) % 4))
        archive.extend(data + b"\0" * (-len(data) % 4))
    return bytes(archive)


def elf(elf_class, machine):
    """The start of an ELF program for a class (1 = 32-bit, 2 = 64-bit) and machine."""
    return b"\x7fELF" + bytes([elf_class, 1, 1]) + b"\0" * 11 + machine.to_bytes(2, "little")


def make_tazpkg(
    path,
    *,
    receipt=RECEIPT,
    compression="lzma",
    magic=b"070701",
    corrupt_checksum=False,
    program=b"#!/bin/sh\nexit 77\n",
):
    payload = _cpio(
        [
            ("fs/usr", b"", stat.S_IFDIR | 0o755),
            ("fs/usr/share/demo.txt", b"text", stat.S_IFREG | 0o644),
            ("fs/usr/bin/demo", program, stat.S_IFREG | 0o755),
        ]
    )
    if compression == "lzma":
        payload = lzma.compress(payload, format=lzma.FORMAT_ALONE)
    else:
        payload = gzip.compress(payload)
    mode = stat.S_IFREG | 0o644
    path.write_bytes(
        _cpio(
            [
                (".", b"", stat.S_IFDIR | 0o755),
                (f"fs.cpio.{compression}", payload, mode),
                ("./receipt", receipt, mode),
                ("files.list", b"/usr/bin/demo\n", mode),
            ],
            magic=magic,
            corrupt_checksum=corrupt_checksum,
        )
    )
    return path
