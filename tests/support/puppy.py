# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import gzip
import hashlib
import io
import lzma
import tarfile

SPECS = (
    b"demo-app-2.1|demo-app|2.1|3|Utility|24K||demo-app-2.1.pet|"
    b"+library,+tool|Demo application|debian|bookworm||\n"
)


def _tar(members):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, data in members:
            member = tarfile.TarInfo(name)
            if isinstance(data, str):
                member.type = tarfile.SYMTYPE
                member.linkname = data
                archive.addfile(member)
            else:
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
    return stream.getvalue()


def _elf(machine, elf_class=2, byte_order="little"):
    header = bytearray(64)
    header[:7] = b"\x7fELF" + bytes((elf_class, 1 if byte_order == "little" else 2, 1))
    header[18:20] = machine.to_bytes(2, byte_order)
    return bytes(header)


def make_pet(path, *, compression="gzip", members=None, with_checksum=True):
    if members is None:
        members = [
            ("demo-app-2.1/pet.specs", SPECS),
            ("demo-app-2.1/usr/bin/demo", _elf(62)),
            ("demo-app-2.1/pinstall.sh", b"#!/bin/sh\nexit 77\n"),
        ]
    data = (gzip.compress if compression == "gzip" else lzma.compress)(_tar(members))
    if with_checksum:
        data += hashlib.md5(data, usedforsecurity=False).hexdigest().encode()
    path.write_bytes(data)
    return path
