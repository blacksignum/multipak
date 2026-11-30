# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import io
import tarfile
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

METADATA = """\
<PISI>
    <Source><Name>demo-source</Name></Source>
    <Package>
        <Name>demo-app</Name>
        <Summary xml:lang="tr">Uygulama</Summary>
        <Summary xml:lang="en">A test application</Summary>
        <RuntimeDependencies>
            <Dependency versionFrom="1.2" releaseTo="9">libdemo</Dependency>
            <Dependency>xdg-utils</Dependency>
        </RuntimeDependencies>
        <History>
            <Update release="12"><Version>2.4_rc1</Version></Update>
            <Update release="11"><Version>2.3</Version></Update>
        </History>
        <Distribution>PisiLinux</Distribution>
        <DistributionRelease>2.0</DistributionRelease>
        <Architecture>x86_64</Architecture>
        <PackageFormat>1.2</PackageFormat>
    </Package>
</PISI>
"""


def make_pisi(path, *, xml=METADATA, compression=ZIP_DEFLATED, with_image=True):
    with ZipFile(path, "w", compression=compression) as archive:
        archive.writestr("metadata.xml", xml)
        archive.writestr("files.xml", "<Files/>")
        if with_image:
            image = io.BytesIO()
            with tarfile.open(fileobj=image, mode="w:xz") as files:
                script = b"#!/bin/sh\nexit 77\n"
                member = tarfile.TarInfo("usr/bin/demo-app")
                member.size = len(script)
                files.addfile(member, io.BytesIO(script))
            archive.writestr("install.tar.xz", image.getvalue(), compress_type=ZIP_STORED)
    return path
