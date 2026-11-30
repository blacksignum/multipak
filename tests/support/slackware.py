# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

import io
import tarfile


def make_slackware(path, *, compression="xz", members=None):
    if members is None:
        members = (
            ("./install/slack-desc", b"# Description\ndemo-app: Demo application\n"),
            ("usr/bin/demo", b"payload"),
        )
    with tarfile.open(path, f"w:{compression}") as archive:
        for name, data in members:
            member = tarfile.TarInfo(name)
            if isinstance(data, str):
                member.type = tarfile.SYMTYPE
                member.linkname = data
                archive.addfile(member)
            else:
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
    return path
