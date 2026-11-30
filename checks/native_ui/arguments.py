# Copyright © 2026 Goulielmos (for the MultiPak Project)
# SPDX-License-Identifier: GPL-3.0-only

"""Explicit input and artifact paths for manual Android checks."""

import argparse
from pathlib import Path

import __main__


def arguments(*, apk=False, reference=False):
    parser = argparse.ArgumentParser(description=__main__.__doc__)
    if apk:
        parser.add_argument("--apk", type=Path, required=True, help="Disposable APK fixture")
    if reference:
        parser.add_argument(
            "--reference",
            type=Path,
            required=True,
            help="Directory with channel JSON files and android11-images archives",
        )
    if not reference:
        parser.add_argument("--output", type=Path, required=True, help="Artifact directory")
    args = parser.parse_args()
    for name in ("apk", "reference"):
        if hasattr(args, name):
            path = getattr(args, name).expanduser().resolve()
            if not (path.is_file() if name == "apk" else path.is_dir()):
                parser.error(f"{name}: path does not exist: {path}")
            setattr(args, name, path)
    if hasattr(args, "output"):
        args.output = args.output.expanduser().resolve()
        args.output.mkdir(parents=True, exist_ok=True)
    return args
